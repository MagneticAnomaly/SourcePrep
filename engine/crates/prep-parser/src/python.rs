//! Python AST analyzer using tree-sitter.
//!
//! Extracts: functions, async functions, classes, methods, imports.
//! Produces nodes and edges compatible with the existing Python PythonAnalyzer output.

use std::path::Path;
use tree_sitter::{Language, Parser, Node};

use crate::{
    stable_edge_id, stable_external_module_id, stable_file_node_id, stable_symbol_node_id,
    EdgeMetadata, NodeMetadata, ParseResult, ParsedEdge, ParsedNode, ParserError,
    Span,
};

fn get_language() -> Language {
    tree_sitter_python::LANGUAGE.into()
}

/// Analyze a Python file and extract symbols + import edges.
pub fn analyze(
    file_path: &str,
    content: &str,
    repo_root: &Path,
) -> Result<ParseResult, ParserError> {
    let mut parser = Parser::new();
    let language = get_language();
    parser
        .set_language(&language)
        .map_err(|e| ParserError::LanguageInit(format!("Python: {}", e)))?;

    let tree = parser.parse(content, None).ok_or_else(|| ParserError::ParseFailed {
        path: file_path.to_string(),
        message: "tree-sitter parse returned None".to_string(),
    })?;

    let root_node = tree.root_node();
    let source = content.as_bytes();
    let file_node_id = stable_file_node_id(file_path);

    let mut result = ParseResult::empty();

    // Symbol extraction is top-level only: nested functions/classes are
    // surfaced by extract_class's body walk, which is sufficient for the
    // graph's symbol coverage.
    let mut cursor = root_node.walk();
    for child in root_node.children(&mut cursor) {
        match child.kind() {
            "function_definition" => {
                extract_function(&child, source, file_path, &file_node_id, None, false, &mut result);
            }
            "decorated_definition" => {
                extract_decorated(&child, source, file_path, &file_node_id, None, &mut result);
            }
            "class_definition" => {
                extract_class(&child, source, file_path, &file_node_id, &mut result);
            }
            _ => {}
        }
    }

    // Phase 136 Part 02: imports are extracted via a SEPARATE tree-wide
    // walk so that statements nested inside function bodies, method
    // bodies, conditional blocks, try/except, or `if TYPE_CHECKING:`
    // guards are captured.  Pre-Phase-136 the top-level walk above
    // missed every indented import, leading to a silent undercount of
    // prep_impact dependents for any module imported via a deferred
    // (function-local) `from .X import Y` — see
    // docs/Phase136_Dogfood-fixes/Part02_PrepImpactBimodalNode/.
    extract_imports_recursive(&root_node, source, file_path, &file_node_id, repo_root, &mut result);

    Ok(result)
}

/// Walk the entire AST and emit import edges for every `import_statement`
/// or `import_from_statement` regardless of nesting depth.  See the call
/// site in `analyze()` for rationale.
fn extract_imports_recursive(
    node: &Node,
    source: &[u8],
    file_path: &str,
    file_node_id: &str,
    repo_root: &Path,
    result: &mut ParseResult,
) {
    let mut cursor = node.walk();
    for child in node.children(&mut cursor) {
        match child.kind() {
            "import_statement" => {
                extract_import(&child, source, file_path, file_node_id, repo_root, result);
            }
            "import_from_statement" => {
                extract_import_from(&child, source, file_path, file_node_id, repo_root, result);
            }
            _ => {
                extract_imports_recursive(&child, source, file_path, file_node_id, repo_root, result);
            }
        }
    }
}

fn node_text<'a>(node: &Node, source: &'a [u8]) -> &'a str {
    node.utf8_text(source).unwrap_or("")
}

fn extract_decorated(
    node: &Node,
    source: &[u8],
    file_path: &str,
    file_node_id: &str,
    parent_qualname: Option<&str>,
    result: &mut ParseResult,
) {
    let mut decorators = Vec::new();
    let mut cursor = node.walk();

    for child in node.children(&mut cursor) {
        match child.kind() {
            "decorator" => {
                // The decorator text is everything after '@'
                let text = node_text(&child, source);
                let dec_name = text.trim_start_matches('@').trim();
                // Extract just the name part (before any parens)
                let name = dec_name.split('(').next().unwrap_or(dec_name).trim();
                decorators.push(name.to_string());
            }
            "function_definition" => {
                extract_function(
                    &child,
                    source,
                    file_path,
                    file_node_id,
                    parent_qualname,
                    false,
                    result,
                );
                // Attach decorators to the last added node
                if let Some(last_node) = result.nodes.last_mut() {
                    if !decorators.is_empty() {
                        last_node.metadata.decorators = Some(decorators.clone());
                    }
                }
            }
            "class_definition" => {
                extract_class(&child, source, file_path, file_node_id, result);
                if let Some(last_node) = result.nodes.last_mut() {
                    if !decorators.is_empty() {
                        last_node.metadata.decorators = Some(decorators.clone());
                    }
                }
            }
            _ => {}
        }
    }
}

fn extract_function(
    node: &Node,
    source: &[u8],
    file_path: &str,
    file_node_id: &str,
    parent_qualname: Option<&str>,
    _is_decorated: bool,
    result: &mut ParseResult,
) {
    let name = node
        .child_by_field_name("name")
        .map(|n| node_text(&n, source))
        .unwrap_or("");

    if name.is_empty() {
        return;
    }

    let is_async = node.kind() == "function_definition"
        && node.child(0).map(|c| c.kind() == "async").unwrap_or(false);

    // Check if actually an async function by looking at the parent or node kind directly
    // tree-sitter Python uses "function_definition" for both, with "async" keyword child
    let start_line = node.start_position().row + 1; // 1-indexed
    let end_line = node.end_position().row + 1;

    let qualname = match parent_qualname {
        Some(parent) => format!("{}.{}", parent, name),
        None => name.to_string(),
    };

    let symbol_type = if parent_qualname.is_some() {
        if is_async { "async_method" } else { "method" }
    } else if is_async {
        "async_function"
    } else {
        "function"
    };

    let is_public = !name.starts_with('_');

    // Extract docstring (first expression_statement > string child of the body)
    let docstring = extract_docstring(node, source);

    let node_id = stable_symbol_node_id(&qualname, file_path, start_line);

    result.nodes.push(ParsedNode {
        id: node_id.clone(),
        kind: "symbol".to_string(),
        name: name.to_string(),
        file_path: file_path.to_string(),
        span: Some(Span { start_line, end_line }),
        language: Some("python".to_string()),
        metadata: NodeMetadata {
            symbol_type: Some(symbol_type.to_string()),
            qualname: Some(qualname),
            is_async: Some(is_async),
            is_public: Some(is_public),
            docstring: docstring.map(|d| truncate_docstring(&d, 500)),
            ..Default::default()
        },
    });

    // Add "contains" edge from file to symbol
    let edge_id = stable_edge_id("contains", file_node_id, &node_id, "");
    result.edges.push(ParsedEdge {
        id: edge_id,
        kind: "contains".to_string(),
        source: file_node_id.to_string(),
        target: node_id,
        metadata: EdgeMetadata {
            confidence: 1.0,
            ..Default::default()
        },
    });
}

fn extract_class(
    node: &Node,
    source: &[u8],
    file_path: &str,
    file_node_id: &str,
    result: &mut ParseResult,
) {
    let name = node
        .child_by_field_name("name")
        .map(|n| node_text(&n, source))
        .unwrap_or("");

    if name.is_empty() {
        return;
    }

    let start_line = node.start_position().row + 1;
    let end_line = node.end_position().row + 1;
    let qualname = name.to_string();
    let is_public = !name.starts_with('_');

    let docstring = extract_docstring(node, source);

    let node_id = stable_symbol_node_id(&qualname, file_path, start_line);

    result.nodes.push(ParsedNode {
        id: node_id.clone(),
        kind: "symbol".to_string(),
        name: name.to_string(),
        file_path: file_path.to_string(),
        span: Some(Span { start_line, end_line }),
        language: Some("python".to_string()),
        metadata: NodeMetadata {
            symbol_type: Some("class".to_string()),
            qualname: Some(qualname.clone()),
            is_public: Some(is_public),
            docstring: docstring.map(|d| truncate_docstring(&d, 500)),
            ..Default::default()
        },
    });

    // Add "contains" edge
    let edge_id = stable_edge_id("contains", file_node_id, &node_id, "");
    result.edges.push(ParsedEdge {
        id: edge_id,
        kind: "contains".to_string(),
        source: file_node_id.to_string(),
        target: node_id.clone(),
        metadata: EdgeMetadata {
            confidence: 1.0,
            ..Default::default()
        },
    });

    // TG-5: Extract inheritance edges from base class list
    // Python grammar: class Foo(Bar, Baz): → superclasses field contains argument_list
    if let Some(superclasses) = node.child_by_field_name("superclasses") {
        let mut cursor = superclasses.walk();
        for child in superclasses.children(&mut cursor) {
            let base_name = match child.kind() {
                "identifier" => node_text(&child, source).to_string(),
                "attribute" => node_text(&child, source).to_string(),
                _ => continue,
            };
            if base_name.is_empty() || base_name == "object" {
                continue;
            }
            let target_id = stable_symbol_node_id(
                &base_name, file_path, child.start_position().row + 1,
            );
            let inh_edge_id = stable_edge_id("inherits", &node_id, &target_id, "");
            result.edges.push(ParsedEdge {
                id: inh_edge_id,
                kind: "inherits".to_string(),
                source: node_id.clone(),
                target: target_id,
                metadata: EdgeMetadata {
                    confidence: 1.0,
                    line: Some(child.start_position().row + 1),
                    ..Default::default()
                },
            });
        }
    }

    // Extract methods from the class body
    if let Some(body) = node.child_by_field_name("body") {
        let mut cursor = body.walk();
        for child in body.children(&mut cursor) {
            match child.kind() {
                "function_definition" => {
                    extract_function(
                        &child,
                        source,
                        file_path,
                        file_node_id,
                        Some(&qualname),
                        false,
                        result,
                    );
                }
                "decorated_definition" => {
                    extract_decorated(
                        &child,
                        source,
                        file_path,
                        file_node_id,
                        Some(&qualname),
                        result,
                    );
                }
                _ => {}
            }
        }
    }
}

fn extract_docstring(node: &Node, source: &[u8]) -> Option<String> {
    // Find the body block, then look for first expression_statement > string
    let body = node.child_by_field_name("body")?;
    let mut cursor = body.walk();
    for child in body.children(&mut cursor) {
        if child.kind() == "expression_statement" {
            let mut inner_cursor = child.walk();
            for inner in child.children(&mut inner_cursor) {
                if inner.kind() == "string" {
                    let text = node_text(&inner, source);
                    // Strip triple quotes
                    let stripped = text
                        .trim_start_matches("\"\"\"")
                        .trim_start_matches("'''")
                        .trim_end_matches("\"\"\"")
                        .trim_end_matches("'''")
                        .trim();
                    if !stripped.is_empty() {
                        return Some(stripped.to_string());
                    }
                }
            }
        }
        // Docstring must be the very first statement
        break;
    }
    None
}

fn truncate_docstring(s: &str, max_len: usize) -> String {
    if s.len() <= max_len {
        s.to_string()
    } else {
        let mut end = max_len.saturating_sub(3);
        while end > 0 && !s.is_char_boundary(end) {
            end -= 1;
        }
        format!("{}...", &s[..end])
    }
}

/// Package roots, relative to the repository root, that absolute imports
/// resolve from. The empty root covers flat layouts and `src` covers the src
/// layout; without it, `prep.core.x` living in `src/prep/core/x.py` stayed
/// external at parse time and was left to the graph's guessing strategies.
/// `PYTHON_SOURCE_ROOTS` in `src/prep/core/trace/analyzers/python_analyzer.py`
/// must stay equal to this list so both analyzers emit the same edges.
const PYTHON_SOURCE_ROOTS: [&str; 2] = ["", "src"];

/// Join repository-relative path parts with `/`, skipping empty and `.`
/// parts. A file at the repository root has an empty directory, and a naive
/// `format!("{dir}/x.py")` would give `/x.py`, which `Path::join` treats as
/// an absolute path.
fn rel_join(parts: &[&str]) -> String {
    parts
        .iter()
        .copied()
        .filter(|p| !p.is_empty() && *p != ".")
        .collect::<Vec<_>>()
        .join("/")
}

/// The first candidate that is a file under `repo_root`.
fn first_existing(repo_root: &Path, candidates: &[String]) -> Option<String> {
    candidates
        .iter()
        .find(|c| repo_root.join(c.as_str()).is_file())
        .cloned()
}

/// Text of a `dotted_name` without whitespace. tree-sitter keeps `a . b` as
/// written, while the module it names is `a.b`.
fn dotted_text(node: &Node, source: &[u8]) -> String {
    node_text(node, source)
        .chars()
        .filter(|c| !c.is_whitespace())
        .collect()
}

/// The names a from-import lists after `import`, each as its original name
/// (`b` for `b as c`), without duplicates. A wildcard import lists none.
fn imported_names(node: &Node, source: &[u8]) -> Vec<String> {
    let mut names: Vec<String> = Vec::new();
    let mut cursor = node.walk();
    for child in node.children_by_field_name("name", &mut cursor) {
        let name_node = if child.kind() == "aliased_import" {
            child.child_by_field_name("name")
        } else {
            Some(child)
        };
        if let Some(name_node) = name_node {
            let name = dotted_text(&name_node, source);
            if !name.is_empty() && !names.contains(&name) {
                names.push(name);
            }
        }
    }
    names
}

fn extract_import(
    node: &Node,
    source: &[u8],
    _file_path: &str,
    file_node_id: &str,
    repo_root: &Path,
    result: &mut ParseResult,
) {
    // import x, import x as y, import x.y.z
    let line = node.start_position().row + 1;
    let mut cursor = node.walk();

    for child in node.children_by_field_name("name", &mut cursor) {
        let module_node = if child.kind() == "aliased_import" {
            child.child_by_field_name("name")
        } else {
            Some(child)
        };
        if let Some(module_node) = module_node {
            let module_name = dotted_text(&module_node, source);
            if !module_name.is_empty() {
                add_import_edge(&module_name, line, file_node_id, repo_root, result);
            }
        }
    }
}

/// Emit the import edges of one `from ... import ...` statement.
///
/// The statement's shape comes from tree-sitter-python's fields (grammar
/// 0.23.6): `module_name` is a `relative_import` (an `import_prefix` of dots
/// plus an optional `dotted_name`) or a `dotted_name`, and each imported
/// name is a `name` field. The edge records the module, never an imported
/// name: an imported name is usually a class or function, and recording it
/// made `from pathlib import Path` look like an import of a module `Path`.
fn extract_import_from(
    node: &Node,
    source: &[u8],
    file_path: &str,
    file_node_id: &str,
    repo_root: &Path,
    result: &mut ParseResult,
) {
    let line = node.start_position().row + 1;
    let Some(module_node) = node.child_by_field_name("module_name") else {
        return;
    };
    let names = imported_names(node, source);

    match module_node.kind() {
        "relative_import" => {
            let mut level = 0;
            let mut module = String::new();
            let mut cursor = module_node.walk();
            for child in module_node.named_children(&mut cursor) {
                match child.kind() {
                    // Counting characters rather than child tokens keeps the
                    // level right however the lexer splits a run of dots.
                    "import_prefix" => level = node_text(&child, source).matches('.').count(),
                    "dotted_name" => module = dotted_text(&child, source),
                    _ => {}
                }
            }
            if level > 0 {
                add_relative_import_edges(
                    &module,
                    level,
                    &names,
                    line,
                    file_path,
                    file_node_id,
                    repo_root,
                    result,
                );
            }
        }
        "dotted_name" => {
            let module = dotted_text(&module_node, source);
            if !module.is_empty() {
                add_from_import_edges(&module, &names, line, file_node_id, repo_root, result);
            }
        }
        _ => {}
    }
}

/// `from pkg import name` binds `name` to the submodule `pkg/name.py` when
/// that file exists, and to an attribute of `pkg` otherwise. Each name is
/// therefore tried as a submodule first, and the module itself gets one edge
/// when some name (or a wildcard) is not a submodule.
fn add_from_import_edges(
    module: &str,
    names: &[String],
    line: usize,
    file_node_id: &str,
    repo_root: &Path,
    result: &mut ParseResult,
) {
    let mut module_needed = names.is_empty();
    for name in names {
        let submodule = format!("{}.{}", module, name);
        match resolve_import(&submodule, repo_root) {
            Some(path) => {
                push_resolved_import_edge(&submodule, &path, line, false, file_node_id, result)
            }
            None => module_needed = true,
        }
    }
    if module_needed {
        add_import_edge(module, line, file_node_id, repo_root, result);
    }
}

fn push_resolved_import_edge(
    import_str: &str,
    resolved_path: &str,
    line: usize,
    relative: bool,
    file_node_id: &str,
    result: &mut ParseResult,
) {
    let target_id = stable_file_node_id(resolved_path);
    let disambiguator = format!("{}:{}", import_str, line);
    let edge_id = stable_edge_id("imports", file_node_id, &target_id, &disambiguator);

    result.edges.push(ParsedEdge {
        id: edge_id,
        kind: "imports".to_string(),
        source: file_node_id.to_string(),
        target: target_id,
        metadata: EdgeMetadata {
            confidence: 1.0,
            import_str: Some(import_str.to_string()),
            line: Some(line),
            relative: relative.then_some(true),
            ..Default::default()
        },
    });
}

fn add_import_edge(
    module: &str,
    line: usize,
    file_node_id: &str,
    repo_root: &Path,
    result: &mut ParseResult,
) {
    if let Some(resolved_path) = resolve_import(module, repo_root) {
        push_resolved_import_edge(module, &resolved_path, line, false, file_node_id, result);
    } else {
        // External module
        let ext_id = stable_external_module_id(module);
        let disambiguator = format!("{}:{}", module, line);
        let edge_id = stable_edge_id("imports", file_node_id, &ext_id, &disambiguator);

        // Add external module node
        result.nodes.push(ParsedNode {
            id: ext_id.clone(),
            kind: "external_module".to_string(),
            name: module.to_string(),
            file_path: String::new(),
            span: None,
            language: None,
            metadata: NodeMetadata {
                external: Some(true),
                ..Default::default()
            },
        });

        result.edges.push(ParsedEdge {
            id: edge_id,
            kind: "imports".to_string(),
            source: file_node_id.to_string(),
            target: ext_id,
            metadata: EdgeMetadata {
                confidence: 0.5,
                import_str: Some(module.to_string()),
                line: Some(line),
                external: Some(true),
                ..Default::default()
            },
        });
    }
}

/// Edges for `from .m import a, b` and `from . import a, b`.
///
/// `level` dots name the importing file's package and then one parent per
/// extra dot. As in [`add_from_import_edges`], each name is tried as a
/// submodule before the module itself. An unresolved relative import emits
/// no edge: it cannot name a third-party package.
#[allow(clippy::too_many_arguments)]
fn add_relative_import_edges(
    module: &str,
    level: usize,
    names: &[String],
    line: usize,
    file_path: &str,
    file_node_id: &str,
    repo_root: &Path,
    result: &mut ParseResult,
) {
    // `file_path` is repo-relative with POSIX separators, so string
    // components avoid platform path separators in the emitted ids.
    let mut package: Vec<&str> = file_path.split('/').collect();
    package.pop();
    for _ in 1..level {
        package.pop();
    }
    let package_dir = package.join("/");
    let module_path = module.replace('.', "/");
    let base_dir = rel_join(&[&package_dir, &module_path]);
    let prefix = ".".repeat(level);

    let mut module_needed = names.is_empty();
    for name in names {
        let name_path = name.replace('.', "/");
        let candidates = [
            rel_join(&[&base_dir, &format!("{}.py", name_path)]),
            rel_join(&[&base_dir, &name_path, "__init__.py"]),
        ];
        match first_existing(repo_root, &candidates) {
            Some(path) => {
                let dotted = if module.is_empty() {
                    name.clone()
                } else {
                    format!("{}.{}", module, name)
                };
                let import_str = format!("{}{}", prefix, dotted);
                push_resolved_import_edge(&import_str, &path, line, true, file_node_id, result);
            }
            None => module_needed = true,
        }
    }
    if !module_needed {
        return;
    }

    // `from . import x` names the package itself, whose code is its
    // `__init__.py`; a sibling `<package>.py` is a different module.
    let candidates = if module.is_empty() {
        vec![rel_join(&[&base_dir, "__init__.py"])]
    } else {
        vec![
            format!("{}.py", base_dir),
            rel_join(&[&base_dir, "__init__.py"]),
        ]
    };
    if let Some(path) = first_existing(repo_root, &candidates) {
        let import_str = format!("{}{}", prefix, module);
        push_resolved_import_edge(&import_str, &path, line, true, file_node_id, result);
    }
}

/// Resolve an absolute module to a repo-relative file, trying each
/// [`PYTHON_SOURCE_ROOTS`] entry in order.
fn resolve_import(module: &str, repo_root: &Path) -> Option<String> {
    let module_path = module.replace('.', "/");
    let module_file = format!("{}.py", module_path);
    for root in PYTHON_SOURCE_ROOTS {
        let candidates = [
            rel_join(&[root, &module_file]),
            rel_join(&[root, &module_path, "__init__.py"]),
        ];
        if let Some(found) = first_existing(repo_root, &candidates) {
            return Some(found);
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ParsedEdge;
    use std::fs;

    fn parse_python(code: &str) -> ParseResult {
        let dir = tempfile::tempdir().unwrap();
        let file = dir.path().join("test.py");
        fs::write(&file, code).unwrap();
        analyze("test.py", code, dir.path()).unwrap()
    }

    #[test]
    fn test_truncate_docstring_multibyte_boundary() {
        // Regression: production panic "byte index 497 is not a char boundary;
        // it is inside '—' (bytes 496..499)". 496 ASCII bytes + em-dash at
        // 496..499 + padding, truncated at max_len=500 → naive &s[..497] splits
        // the em-dash and panics. The fix must back off to the char boundary.
        let mut s = "a".repeat(496);
        s.push('—'); // 3-byte char at bytes 496..499
        s.push_str(&"b".repeat(200));
        let truncated = truncate_docstring(&s, 500);
        assert!(truncated.ends_with("..."));
        // Em-dash must be fully included or fully excluded — never split.
        let body = &truncated[..truncated.len() - 3];
        assert!(body.len() <= 497);
        assert!(!body.is_empty());
    }

    #[test]
    fn test_docstring_with_multibyte_char_at_truncate_boundary() {
        // Same regression through the analyzer: a docstring over 500 bytes
        // whose em-dash straddles the truncation point must not panic.
        let doc_body = format!("{}—{}", "x".repeat(496), "y".repeat(50));
        let code = format!("def f():\n    \"\"\"{doc_body}\"\"\"\n    pass\n");
        let result = parse_python(&code);
        assert_eq!(result.nodes.len(), 1);
        let doc = result.nodes[0]
            .metadata
            .docstring
            .as_deref()
            .expect("docstring should be present");
        assert!(doc.ends_with("..."));
        assert!(doc.len() <= 500);
    }

    #[test]
    fn test_truncate_docstring_multibyte_unicode_heavy() {
        // All-multi-byte content: every truncation attempt must stay on a
        // character boundary regardless of max_len.
        let s: String = std::iter::repeat('界').take(300).collect();
        for max_len in (4..=s.len()).step_by(37) {
            let out = truncate_docstring(&s, max_len);
            assert!(out.len() <= max_len);
        }
    }

    #[test]
    fn test_simple_function() {
        let result = parse_python("def hello():\n    \"\"\"Say hello.\"\"\"\n    pass\n");

        assert_eq!(result.nodes.len(), 1);
        assert_eq!(result.nodes[0].name, "hello");
        assert_eq!(result.nodes[0].metadata.symbol_type.as_deref(), Some("function"));
        assert_eq!(result.nodes[0].metadata.docstring.as_deref(), Some("Say hello."));
        assert_eq!(result.nodes[0].metadata.is_public, Some(true));

        assert_eq!(result.edges.len(), 1);
        assert_eq!(result.edges[0].kind, "contains");
    }

    #[test]
    fn test_class_with_methods() {
        let code = r#"
class MyClass:
    """A test class."""
    def __init__(self):
        pass

    def public_method(self):
        pass

    def _private_method(self):
        pass
"#;
        let result = parse_python(code);

        // Should have: class + __init__ + public_method + _private_method = 4 nodes
        assert_eq!(result.nodes.len(), 4);

        let class_node = result.nodes.iter().find(|n| n.name == "MyClass").unwrap();
        assert_eq!(class_node.metadata.symbol_type.as_deref(), Some("class"));
        assert_eq!(class_node.metadata.docstring.as_deref(), Some("A test class."));

        let init_node = result.nodes.iter().find(|n| n.name == "__init__").unwrap();
        assert_eq!(init_node.metadata.symbol_type.as_deref(), Some("method"));
        assert_eq!(init_node.metadata.qualname.as_deref(), Some("MyClass.__init__"));
        assert_eq!(init_node.metadata.is_public, Some(false));

        let pub_method = result.nodes.iter().find(|n| n.name == "public_method").unwrap();
        assert_eq!(pub_method.metadata.is_public, Some(true));
        assert_eq!(pub_method.metadata.qualname.as_deref(), Some("MyClass.public_method"));
    }

    #[test]
    fn test_import_external() {
        let code = "import os\nimport json\n";
        let result = parse_python(code);

        // Should have 2 external module nodes and 2 import edges
        let ext_nodes: Vec<_> = result.nodes.iter().filter(|n| n.kind == "external_module").collect();
        assert_eq!(ext_nodes.len(), 2);

        let import_edges: Vec<_> = result.edges.iter().filter(|e| e.kind == "imports").collect();
        assert_eq!(import_edges.len(), 2);

        assert!(import_edges.iter().all(|e| e.metadata.external == Some(true)));
    }

    #[test]
    fn test_import_from_external() {
        let code = "from os.path import join\n";
        let result = parse_python(code);

        let import_edges: Vec<_> = result.edges.iter().filter(|e| e.kind == "imports").collect();
        assert_eq!(import_edges.len(), 1);
        assert_eq!(import_edges[0].metadata.external, Some(true));
        assert_eq!(
            import_edges[0].metadata.import_str.as_deref(),
            Some("os.path")
        );
        assert_eq!(import_edges[0].target, "ext:os.path");
    }

    /// Writes `files` into a fresh repository, then parses `code` as
    /// `file_path` inside it, so import resolution sees the files on disk.
    fn parse_in_repo(files: &[&str], file_path: &str, code: &str) -> ParseResult {
        let dir = tempfile::tempdir().unwrap();
        for path in files.iter().copied().chain(std::iter::once(file_path)) {
            let full = dir.path().join(path);
            fs::create_dir_all(full.parent().unwrap()).unwrap();
            fs::write(&full, "").unwrap();
        }
        fs::write(dir.path().join(file_path), code).unwrap();
        analyze(file_path, code, dir.path()).unwrap()
    }

    fn import_edges(result: &ParseResult) -> Vec<&ParsedEdge> {
        result
            .edges
            .iter()
            .filter(|e| e.kind == "imports")
            .collect()
    }

    #[test]
    fn test_import_from_records_module_not_last_name() {
        let result = parse_in_repo(&["a/b.py"], "test.py", "from a.b import c, D\n");
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 1, "one statement, one module: {edges:?}");
        assert_eq!(edges[0].metadata.import_str.as_deref(), Some("a.b"));
        assert_eq!(edges[0].target, "file:a/b.py");
    }

    #[test]
    fn test_import_from_stdlib_stays_external() {
        let result = parse_python("from pathlib import Path\n");
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 1);
        assert_eq!(edges[0].target, "ext:pathlib");
        assert_eq!(edges[0].metadata.import_str.as_deref(), Some("pathlib"));
    }

    #[test]
    fn test_import_from_parenthesized_and_aliased() {
        let code = "from a.b import (c as d,\n    e,\n)\n";
        let result = parse_in_repo(&["a/b.py"], "test.py", code);
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 1, "{edges:?}");
        assert_eq!(edges[0].metadata.import_str.as_deref(), Some("a.b"));
        assert_eq!(edges[0].target, "file:a/b.py");
    }

    #[test]
    fn test_relative_import_single_dot() {
        let result = parse_in_repo(
            &["pkg/__init__.py", "pkg/x.py"],
            "pkg/m.py",
            "from .x import y\n",
        );
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 1, "{edges:?}");
        assert_eq!(edges[0].target, "file:pkg/x.py");
        assert_eq!(edges[0].metadata.import_str.as_deref(), Some(".x"));
        assert_eq!(edges[0].metadata.relative, Some(true));
    }

    #[test]
    fn test_relative_import_two_dots() {
        let result = parse_in_repo(
            &["pkg/__init__.py", "pkg/core.py", "pkg/sub/__init__.py"],
            "pkg/sub/m.py",
            "from ..core import z\n",
        );
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 1, "{edges:?}");
        assert_eq!(edges[0].target, "file:pkg/core.py");
        assert_eq!(edges[0].metadata.import_str.as_deref(), Some("..core"));
    }

    #[test]
    fn test_relative_import_dot_only_submodule() {
        let result = parse_in_repo(
            &["pkg/__init__.py", "pkg/x.py"],
            "pkg/m.py",
            "from . import x\n",
        );
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 1, "the submodule, not the package: {edges:?}");
        assert_eq!(edges[0].target, "file:pkg/x.py");
        assert_eq!(edges[0].metadata.import_str.as_deref(), Some(".x"));
    }

    #[test]
    fn test_relative_import_dot_only_falls_back_to_package() {
        // `helper` is not a submodule, so it is an attribute of the package
        // and the dependency is the package's __init__.py; `x` is a submodule.
        let result = parse_in_repo(
            &["pkg/__init__.py", "pkg/x.py"],
            "pkg/m.py",
            "from . import x, helper\n",
        );
        let mut targets: Vec<&str> = import_edges(&result)
            .iter()
            .map(|e| e.target.as_str())
            .collect();
        targets.sort();
        assert_eq!(targets, vec!["file:pkg/__init__.py", "file:pkg/x.py"]);
    }

    #[test]
    fn test_src_layout_absolute_import() {
        let files = [
            "src/prep/__init__.py",
            "src/prep/core/__init__.py",
            "src/prep/core/llm_client.py",
        ];
        let result = parse_in_repo(
            &files,
            "src/prep/core/swarm.py",
            "from prep.core.llm_client import LLMClient\nimport prep.core.llm_client as lc\n",
        );
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 2, "{edges:?}");
        for edge in &edges {
            assert_eq!(edge.target, "file:src/prep/core/llm_client.py");
            assert_eq!(
                edge.metadata.import_str.as_deref(),
                Some("prep.core.llm_client")
            );
        }
    }

    #[test]
    fn test_absolute_from_import_prefers_submodule() {
        let files = [
            "src/prep/__init__.py",
            "src/prep/core/__init__.py",
            "src/prep/core/llm_client.py",
        ];
        let result = parse_in_repo(
            &files,
            "src/prep/server.py",
            "from prep.core import llm_client\n",
        );
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 1, "{edges:?}");
        assert_eq!(edges[0].target, "file:src/prep/core/llm_client.py");
        assert_eq!(
            edges[0].metadata.import_str.as_deref(),
            Some("prep.core.llm_client")
        );
    }

    #[test]
    fn test_wildcard_import_records_module() {
        let result = parse_in_repo(&["a/b.py"], "test.py", "from a.b import *\n");
        let edges = import_edges(&result);
        assert_eq!(edges.len(), 1, "{edges:?}");
        assert_eq!(edges[0].target, "file:a/b.py");
    }

    #[test]
    fn test_private_function() {
        let code = "def _helper():\n    pass\n";
        let result = parse_python(code);

        assert_eq!(result.nodes[0].metadata.is_public, Some(false));
    }

    #[test]
    fn test_empty_file() {
        let result = parse_python("");
        assert!(result.nodes.is_empty());
        assert!(result.edges.is_empty());
    }

    // Phase 136 Part 02 regression — indented imports must be captured.
    // Pre-Phase-136 the parser only walked top-level children and silently
    // dropped any import nested inside a function body, class body, or
    // conditional.  This biased prep_impact dependent counts toward zero
    // for any module imported via a deferred (function-local) import.

    #[test]
    fn test_import_inside_function_body() {
        let code = "def use_it():\n    from os import path\n    return path.sep\n";
        let result = parse_python(code);
        let import_edges: Vec<_> = result.edges.iter()
            .filter(|e| e.kind == "imports").collect();
        assert_eq!(import_edges.len(), 1, "Indented import inside function body must be captured");
    }

    #[test]
    fn test_import_inside_method_body() {
        let code = "class Foo:\n    def bar(self):\n        from json import dumps\n        return dumps({})\n";
        let result = parse_python(code);
        let import_edges: Vec<_> = result.edges.iter()
            .filter(|e| e.kind == "imports").collect();
        assert_eq!(import_edges.len(), 1, "Indented import inside method body must be captured");
    }

    #[test]
    fn test_import_inside_if_block() {
        let code = "import sys\nif sys.version_info >= (3, 10):\n    from typing import TypeAlias\n";
        let result = parse_python(code);
        let import_edges: Vec<_> = result.edges.iter()
            .filter(|e| e.kind == "imports").collect();
        // sys (top-level) + TypeAlias-via-typing (conditional)
        assert_eq!(import_edges.len(), 2, "Conditional import must be captured");
    }

    #[test]
    fn test_import_inside_try_except() {
        let code = "try:\n    from fast_lib import fast_op\nexcept ImportError:\n    from slow_lib import slow_op as fast_op\n";
        let result = parse_python(code);
        let import_edges: Vec<_> = result.edges.iter()
            .filter(|e| e.kind == "imports").collect();
        // Both branches of try/except must surface
        assert_eq!(import_edges.len(), 2, "Both try/except imports must be captured");
    }

    #[test]
    fn test_deeply_nested_import() {
        // 3 levels deep: class → method → if-block → import
        let code = "class A:\n    def b(self):\n        if True:\n            from os import path\n";
        let result = parse_python(code);
        let import_edges: Vec<_> = result.edges.iter()
            .filter(|e| e.kind == "imports").collect();
        assert_eq!(import_edges.len(), 1, "Deeply nested import must be captured");
    }

    #[test]
    fn test_top_level_imports_not_duplicated() {
        // A top-level import must still be emitted exactly once after the
        // recursive walk is added (regression: full-tree walk could
        // double-emit if the symbol pass also processed imports).
        let code = "import os\nimport json\n";
        let result = parse_python(code);
        let import_edges: Vec<_> = result.edges.iter()
            .filter(|e| e.kind == "imports").collect();
        assert_eq!(import_edges.len(), 2, "Top-level imports must not double-emit");
    }
}
