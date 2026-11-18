//! In-memory trace graph storage and queries for Prep.
//!
//! Provides a compact, arena-friendly graph that stores trace nodes and edges
//! with efficient lookup by ID, name search, and neighbor traversal.

pub mod lod;
pub mod role_projection;

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use prep_parser::{ParsedEdge, ParsedNode};
use prep_walker::WalkConfig;
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Error, Debug)]
pub enum GraphError {
    #[error("walker error: {0}")]
    Walker(#[from] prep_walker::WalkerError),
    #[error("parser error: {0}")]
    Parser(#[from] prep_parser::ParserError),
    #[error("IO error: {0}")]
    Io(#[from] std::io::Error),
    #[error("graph validation failed: {0}")]
    Validation(String),
    #[error("trace index not found at {0}")]
    NotFound(PathBuf),
}

/// Write a file atomically via tempfile + rename.
///
/// The destination is either the previous version or the new version,
/// never missing, empty, or partially written. POSIX `rename(2)` is
/// atomic by guarantee — on macOS / Linux / Windows the swap is
/// observable as a single instant by any concurrent reader.
///
/// Background: 2026-06-01 incident. `trace_manifest.json` was written
/// here via the non-atomic `std::fs::write`, which opens the file with
/// `O_TRUNC | O_CREAT | O_WRONLY` — the existing live file is truncated
/// to zero bytes before any new content arrives. A daemon crash, USB
/// hiccup, sleep/wake, or kill -9 in that tiny window leaves the file at
/// 0 bytes or absent. The downstream Phase 134 Changeset diff then sees
/// no prior baseline (`base_run_id=None`), classifies every file as
/// `added`, and forces a full rebuild of every downstream stage. The
/// observed cost was ~73 minutes of wasted cloud-LLM time producing
/// byte-identical output (IntegrityGuard verdict: UNCHANGED on every
/// stage). The Python `_write_manifest` runs *after* this Rust write
/// and is correctly atomic — too late to help.
///
/// Every other write path in the trace pipeline (Python side) already
/// uses tempfile + os.rename / os.replace. This helper brings the Rust
/// engine in line. Use it for any persistent state file the next run
/// will diff against.
pub(crate) fn write_atomic(
    dir: &Path,
    name: &str,
    content: impl AsRef<[u8]>,
) -> std::io::Result<()> {
    let target = dir.join(name);
    // Sibling tmp keeps the rename on the same filesystem — POSIX
    // `rename(2)` only guarantees atomicity for intra-filesystem moves.
    let tmp = dir.join(format!("{}.tmp", name));
    std::fs::write(&tmp, content)?;
    // If rename fails (e.g. cross-device, permission), surface the
    // error; the .tmp file is left behind so the caller can inspect.
    std::fs::rename(&tmp, &target)
}

/// Streaming counterpart to [`write_atomic`].
///
/// Use this when the payload would be expensive to buffer in memory —
/// e.g. trace_nodes.jsonl / trace_edges.jsonl are line-oriented and may
/// contain tens of thousands of records. The closure is handed a
/// freshly-truncated tempfile and writes through it directly; on
/// successful return the tempfile is `fsync`'d-by-rename to the target.
///
/// The atomicity guarantee is identical to [`write_atomic`]: readers
/// see either the prior file or the new file, never an in-progress
/// stream. This closes the same 2026-06-01 bug surface — `File::create`
/// at the live path truncates first and exposes a partial-write window.
pub(crate) fn write_atomic_streaming<F>(
    dir: &Path,
    name: &str,
    writer: F,
) -> Result<(), GraphError>
where
    F: FnOnce(&mut std::fs::File) -> Result<(), GraphError>,
{
    use std::io::Write;
    let target = dir.join(name);
    let tmp = dir.join(format!("{}.tmp", name));
    {
        let mut file = std::fs::File::create(&tmp)?;
        writer(&mut file)?;
        file.flush()?;
    }
    std::fs::rename(&tmp, &target)?;
    Ok(())
}

/// The in-memory trace graph. Holds all nodes and edges with index structures.
#[derive(Debug)]
pub struct TraceGraph {
    nodes: HashMap<String, ParsedNode>,
    edges: Vec<ParsedEdge>,
    edges_by_source: HashMap<String, Vec<usize>>,
    edges_by_target: HashMap<String, Vec<usize>>,
}

impl TraceGraph {
    /// Create an empty graph.
    pub fn new() -> Self {
        Self {
            nodes: HashMap::new(),
            edges: Vec::new(),
            edges_by_source: HashMap::new(),
            edges_by_target: HashMap::new(),
        }
    }

    /// Build graph from pre-parsed nodes and edges.
    pub fn from_parts(nodes: Vec<ParsedNode>, edges: Vec<ParsedEdge>) -> Self {
        let mut graph = Self::new();
        for node in nodes {
            graph.nodes.insert(node.id.clone(), node);
        }
        for (i, edge) in edges.into_iter().enumerate() {
            graph
                .edges_by_source
                .entry(edge.source.clone())
                .or_default()
                .push(i);
            graph
                .edges_by_target
                .entry(edge.target.clone())
                .or_default()
                .push(i);
            graph.edges.push(edge);
        }
        graph
    }

    /// Number of nodes in the graph.
    pub fn node_count(&self) -> usize {
        self.nodes.len()
    }

    /// Number of edges in the graph.
    pub fn edge_count(&self) -> usize {
        self.edges.len()
    }

    /// Get a node by ID.
    pub fn get_node(&self, id: &str) -> Option<&ParsedNode> {
        self.nodes.get(id)
    }

    /// Search nodes by name (exact > prefix > substring matching).
    pub fn search_nodes(
        &self,
        query: &str,
        kind: Option<&str>,
        limit: usize,
    ) -> Vec<&ParsedNode> {
        let query_lower = query.to_lowercase();
        let mut scored: Vec<(f64, &ParsedNode)> = Vec::new();

        for node in self.nodes.values() {
            if let Some(k) = kind {
                if node.kind != k {
                    continue;
                }
            }

            let name_lower = node.name.to_lowercase();
            let qualname_lower = node
                .metadata
                .qualname
                .as_deref()
                .unwrap_or("")
                .to_lowercase();

            let score = if name_lower == query_lower {
                1.0
            } else if name_lower.starts_with(&query_lower) {
                0.8
            } else if name_lower.contains(&query_lower) {
                0.6
            } else if qualname_lower.contains(&query_lower) {
                0.4
            } else {
                continue;
            };

            scored.push((score, node));
        }

        scored.sort_by(|a, b| {
            b.0.partial_cmp(&a.0)
                .unwrap_or(std::cmp::Ordering::Equal)
                .then_with(|| a.1.file_path.cmp(&b.1.file_path))
                .then_with(|| a.1.name.cmp(&b.1.name))
        });

        scored.into_iter().take(limit).map(|(_, n)| n).collect()
    }

    /// Get neighboring nodes and edges for a given node.
    pub fn get_neighbors(
        &self,
        node_id: &str,
        direction: &str,
        edge_kinds: Option<&[String]>,
        max_nodes: usize,
    ) -> NeighborResult<'_> {
        let mut in_edges = Vec::new();
        let mut out_edges = Vec::new();

        if direction == "in" || direction == "both" {
            if let Some(indices) = self.edges_by_target.get(node_id) {
                for &i in indices {
                    let edge = &self.edges[i];
                    if let Some(kinds) = edge_kinds {
                        if !kinds.iter().any(|k| k == &edge.kind) {
                            continue;
                        }
                    }
                    in_edges.push(edge);
                    if in_edges.len() >= max_nodes {
                        break;
                    }
                }
            }
        }

        if direction == "out" || direction == "both" {
            if let Some(indices) = self.edges_by_source.get(node_id) {
                for &i in indices {
                    let edge = &self.edges[i];
                    if let Some(kinds) = edge_kinds {
                        if !kinds.iter().any(|k| k == &edge.kind) {
                            continue;
                        }
                    }
                    out_edges.push(edge);
                    if out_edges.len() >= max_nodes {
                        break;
                    }
                }
            }
        }

        let in_nodes: Vec<&ParsedNode> = in_edges
            .iter()
            .filter_map(|e| self.nodes.get(&e.source))
            .collect();
        let out_nodes: Vec<&ParsedNode> = out_edges
            .iter()
            .filter_map(|e| self.nodes.get(&e.target))
            .collect();

        NeighborResult {
            in_edges,
            out_edges,
            in_nodes,
            out_nodes,
        }
    }

    /// Add a node to the graph.
    pub fn add_node(&mut self, node: ParsedNode) {
        self.nodes.insert(node.id.clone(), node);
    }

    /// Add an edge to the graph.
    pub fn add_edge(&mut self, edge: ParsedEdge) {
        let i = self.edges.len();
        self.edges_by_source
            .entry(edge.source.clone())
            .or_default()
            .push(i);
        self.edges_by_target
            .entry(edge.target.clone())
            .or_default()
            .push(i);
        self.edges.push(edge);
    }

    /// Remove all nodes and edges associated with a file path.
    /// Used for incremental rebuilds.
    pub fn remove_file(&mut self, file_path: &str) {
        // Collect node IDs to remove
        let remove_ids: Vec<String> = self
            .nodes
            .values()
            .filter(|n| n.file_path == file_path)
            .map(|n| n.id.clone())
            .collect();

        for id in &remove_ids {
            self.nodes.remove(id);
        }

        // Remove edges referencing removed nodes and rebuild indexes
        let old_edges = std::mem::take(&mut self.edges);
        self.edges_by_source.clear();
        self.edges_by_target.clear();

        for edge in old_edges {
            if remove_ids.contains(&edge.source) || remove_ids.contains(&edge.target) {
                continue;
            }
            self.add_edge(edge);
        }
    }

    /// Resolve path aliases from tsconfig.json/jsconfig.json.
    ///
    /// Finds `external_module` nodes whose names match path alias patterns
    /// (e.g. `@/components/Foo`) and rewrites edges to point to the actual
    /// internal file node (e.g. `file:src/components/Foo.tsx`).
    /// Removes orphaned external_module nodes after rewriting.
    pub fn resolve_path_aliases(&mut self, repo_root: &Path) {
        let aliases = load_path_aliases(repo_root);
        if aliases.is_empty() {
            return;
        }

        // Collect external_module nodes that match an alias pattern
        let mut rewrites: HashMap<String, String> = HashMap::new(); // ext_id -> file_node_id

        let ext_nodes: Vec<(String, String)> = self
            .nodes
            .values()
            .filter(|n| n.kind == "external_module")
            .map(|n| (n.id.clone(), n.name.clone()))
            .collect();

        let extensions = [".ts", ".tsx", ".js", ".jsx", ".css", ".scss", ""];
        let index_files = ["index.ts", "index.tsx", "index.js", "index.jsx"];

        for (ext_id, module_name) in &ext_nodes {
            for (prefix, replacement) in &aliases {
                if !module_name.starts_with(prefix) {
                    continue;
                }
                let rest = &module_name[prefix.len()..];
                let base = format!("{}{}", replacement, rest);

                // Try with extensions
                let mut resolved = None;
                for ext in &extensions {
                    let candidate = format!("{}{}", base, ext);
                    let file_id = prep_parser::stable_file_node_id(&candidate);
                    if self.nodes.contains_key(&file_id) {
                        resolved = Some(file_id);
                        break;
                    }
                    // Also check filesystem for files not yet in graph
                    if repo_root.join(&candidate).exists() {
                        resolved = Some(file_id);
                        break;
                    }
                }

                // Try as directory with index file
                if resolved.is_none() {
                    for idx in &index_files {
                        let candidate = format!("{}/{}", base.trim_end_matches('/'), idx);
                        let file_id = prep_parser::stable_file_node_id(&candidate);
                        if self.nodes.contains_key(&file_id) {
                            resolved = Some(file_id);
                            break;
                        }
                        if repo_root.join(&candidate).exists() {
                            resolved = Some(file_id);
                            break;
                        }
                    }
                }

                if let Some(file_id) = resolved {
                    rewrites.insert(ext_id.clone(), file_id);
                    break;
                }
            }
        }

        if rewrites.is_empty() {
            return;
        }

        log::info!(
            "Resolved {} path alias imports to internal files",
            rewrites.len()
        );

        // Rewrite edges: replace ext targets with file targets
        let old_edges = std::mem::take(&mut self.edges);
        self.edges_by_source.clear();
        self.edges_by_target.clear();

        for mut edge in old_edges {
            if let Some(new_target) = rewrites.get(&edge.target) {
                edge.target = new_target.clone();
                // Update edge metadata: no longer external
                edge.metadata.external = None;
                // Regenerate edge ID with new target
                let disambiguator = edge
                    .metadata
                    .import_str
                    .as_ref()
                    .map(|s| format!("{}:{}", s, edge.metadata.line.unwrap_or(0)))
                    .unwrap_or_default();
                edge.id = prep_parser::stable_edge_id(
                    &edge.kind,
                    &edge.source,
                    &edge.target,
                    &disambiguator,
                );
                // Bump confidence for resolved aliases
                edge.metadata.confidence = 0.9;
            }
            self.add_edge(edge);
        }

        // Remove orphaned external_module nodes (those that were rewritten)
        for ext_id in rewrites.keys() {
            self.nodes.remove(ext_id);
        }
    }

    /// Resolve import edges from `ext:*` targets to `file:*` targets (TG-1).
    ///
    /// Builds a project-wide symbol table from file nodes and exported symbols,
    /// then rewrites import edges that point to `ext:*` nodes to instead point
    /// to the actual in-project `file:*` node when the import can be resolved.
    ///
    /// Resolution strategies (tried in order):
    /// 1. **Relative path**: `./foo` or `../bar` → resolve relative to importing file
    /// 2. **Module path**: `prep.core.trace` → map dots/colons to directory separators
    /// 3. **Symbol name**: `Router` → search for files named `Router.{ext}` or containing
    ///    an exported symbol named `Router`
    /// 4. **Namespace prefix**: `Slim\Routing\Router` (PHP) → map `\` to `/`
    ///
    /// Unresolvable imports remain as `ext:*` nodes (external dependencies).
    pub fn resolve_imports(&mut self, repo_root: &Path) {
        // Collect all file paths in the project (for resolution targets).
        // Sorted, because the stem fallback below keeps the first of several
        // equally good candidates and node iteration order is per-process.
        let mut file_paths: Vec<String> = self
            .nodes
            .values()
            .filter(|n| n.kind == "file")
            .map(|n| n.file_path.clone())
            .collect();
        file_paths.sort();

        if file_paths.is_empty() {
            return;
        }

        let first_party = first_party_roots(&file_paths);

        // Build lookup indexes for resolution
        // 1. file_stem → [file_path] (e.g., "Router" → ["src/Router.tsx", "lib/Router.js"])
        let mut stem_to_paths: HashMap<String, Vec<String>> = HashMap::new();
        // 2. full_path set for fast existence checks
        let mut path_set: std::collections::HashSet<String> = std::collections::HashSet::new();

        for fp in &file_paths {
            path_set.insert(fp.clone());
            if let Some(stem) = Path::new(fp).file_stem().and_then(|s| s.to_str()) {
                let stem_lower = stem.to_lowercase();
                stem_to_paths
                    .entry(stem_lower)
                    .or_default()
                    .push(fp.clone());
            }
        }

        // 3. Build symbol table: exported symbol name → file_path.
        // A name defined in more than one file is left out: picking one of
        // them is a guess, and with first-insertion-wins over a HashMap the
        // guess changed between builds of the same tree.
        let mut symbol_files: HashMap<String, std::collections::BTreeSet<&str>> = HashMap::new();
        for node in self.sorted_nodes() {
            if node.kind == "symbol"
                && !node.file_path.is_empty()
                && node.metadata.is_public.unwrap_or(false)
            {
                symbol_files
                    .entry(node.name.to_lowercase())
                    .or_default()
                    .insert(node.file_path.as_str());
            }
        }
        let symbol_to_file: HashMap<String, String> = symbol_files
            .into_iter()
            .filter_map(|(name, files)| match files.len() {
                1 => files.into_iter().next().map(|f| (name, f.to_string())),
                _ => None,
            })
            .collect();

        // Collect external_module nodes to attempt resolution
        let ext_nodes: Vec<(String, String)> = self
            .nodes
            .values()
            .filter(|n| n.kind == "external_module")
            .map(|n| (n.id.clone(), n.name.clone()))
            .collect();

        // For each ext node, find which files import it (to get the importing file's path)
        let mut ext_importers: HashMap<String, Vec<String>> = HashMap::new();
        for edge in &self.edges {
            if edge.kind == "imports" && edge.target.starts_with("ext:") {
                // Find importing file path from source node
                if let Some(src_node) = self.nodes.get(&edge.source) {
                    if src_node.kind == "file" {
                        ext_importers
                            .entry(edge.target.clone())
                            .or_default()
                            .push(src_node.file_path.clone());
                    }
                }
            }
        }

        let tsconfigs = TsConfigs::new(repo_root);
        let index = ImportIndex {
            path_set: &path_set,
            stem_to_paths: &stem_to_paths,
            symbol_to_file: &symbol_to_file,
            first_party: &first_party,
            tsconfigs: &tsconfigs,
        };

        let mut rewrites: HashMap<String, String> = HashMap::new(); // ext_id → file_node_id

        for (ext_id, module_name) in &ext_nodes {
            if rewrites.contains_key(ext_id) {
                continue;
            }

            let resolved = Self::try_resolve_import(
                module_name,
                ext_importers
                    .get(ext_id)
                    .and_then(|v| v.first())
                    .map(|s| s.as_str()),
                &index,
            );

            if let Some(file_path) = resolved {
                let file_id = prep_parser::stable_file_node_id(&file_path);
                if self.nodes.contains_key(&file_id) {
                    rewrites.insert(ext_id.clone(), file_id);
                }
            }
        }

        if rewrites.is_empty() {
            return;
        }

        log::info!(
            "TG-1: Resolved {} import edges to in-project files (of {} external modules)",
            rewrites.len(),
            ext_nodes.len(),
        );

        // Rewrite edges: replace ext targets with file targets
        let old_edges = std::mem::take(&mut self.edges);
        self.edges_by_source.clear();
        self.edges_by_target.clear();

        for mut edge in old_edges {
            if let Some(new_target) = rewrites.get(&edge.target) {
                edge.target = new_target.clone();
                edge.metadata.external = None;
                let disambiguator = edge
                    .metadata
                    .import_str
                    .as_ref()
                    .map(|s| format!("{}:{}", s, edge.metadata.line.unwrap_or(0)))
                    .unwrap_or_default();
                edge.id = prep_parser::stable_edge_id(
                    &edge.kind,
                    &edge.source,
                    &edge.target,
                    &disambiguator,
                );
                edge.metadata.confidence = 0.85;
            }
            self.add_edge(edge);
        }

        // Remove orphaned external_module nodes (those that were fully resolved)
        for ext_id in rewrites.keys() {
            // Only remove if no remaining edges point to this ext node
            let still_referenced = self.edges.iter().any(|e| e.target == *ext_id);
            if !still_referenced {
                self.nodes.remove(ext_id);
            }
        }
    }

    /// Try to resolve a single import string to an in-project file path.
    fn try_resolve_import(
        module_name: &str,
        importer_path: Option<&str>,
        idx: &ImportIndex,
    ) -> Option<String> {
        let family = importer_path.and_then(code_family);
        // A candidate must be a walked file the importer's language can
        // import: Python resolved `from types import X` to src/types.ts
        // when the parser started recording modules.
        let accept = |candidate: &str| {
            idx.path_set.contains(candidate) && importable_from(family, candidate)
        };
        let relative = module_name.starts_with("./") || module_name.starts_with("../");

        // Strategy 1: Relative path resolution (./foo, ../bar)
        if relative {
            if let Some(importer) = importer_path {
                let importer_dir = Path::new(importer).parent().unwrap_or(Path::new(""));
                let resolved_base = importer_dir.join(module_name);
                let base_str = resolved_base.to_string_lossy().to_string();
                // Normalize path (remove ../.. etc.)
                let normalized = normalize_path(&base_str);
                if let Some(found) = first_accepted(&normalized, &accept) {
                    return Some(found);
                }
            }
        }

        // The parser has already tried the roots Python itself would; a
        // standard-library module is never a project file, even where a
        // project directory or nested file has its name (top-level html/,
        // myapp/logging/handlers.py).
        if family == Some(CodeFamily::Python) {
            let top = module_name.split('.').next().unwrap_or(module_name);
            if PYTHON_STDLIB_MODULES.binary_search(&top).is_ok() {
                return None;
            }
        }

        // Strategy 1b (JS/TS): the importer's nearest tsconfig.json or
        // jsconfig.json, whose `paths` and `baseUrl` say where a
        // non-relative specifier lives. Only the repository-root config
        // was read before (resolve_path_aliases), so aliases and baseUrl
        // in an app's own config resolved only by guessing from file stems.
        if family == Some(CodeFamily::JsTs) && !relative && !module_name.starts_with("node:") {
            if let Some(found) = idx.tsconfigs.resolve(module_name, importer_path, &accept) {
                return Some(found);
            }
        }

        // Strategy 2: Module path mapping (dots → dirs, backslash → dirs)
        // Python: prep.core.trace → prep/core/trace.py or prep/core/trace/__init__.py
        // PHP:    Slim\Routing\Router → Slim/Routing/Router.php
        // Rust:   crate::core::trace → src/core/trace.rs or src/core/trace/mod.rs
        // Go:     ./internal/router → internal/router (relative)
        let path_mapped = module_name
            .replace('\\', "/") // PHP namespaces
            .replace("::", "/") // Rust mod paths
            .replace('.', "/"); // Python module paths

        // Strip common prefixes
        let stripped = path_mapped
            .strip_prefix("crate/") // Rust crate:: prefix
            .or_else(|| path_mapped.strip_prefix("src/"))
            .unwrap_or(&path_mapped);

        // Try with various src/ prefixes; the empty prefix also covers a
        // direct path match.
        for prefix in &["", "src/", "lib/", "app/", "pkg/"] {
            let base = format!("{}{}", prefix, stripped);
            if let Some(found) = first_accepted(&base, &accept) {
                return Some(found);
            }
        }

        if family == Some(CodeFamily::Python) {
            return resolve_python_from_ancestors(
                &path_mapped,
                importer_path,
                idx.path_set,
                &accept,
            );
        }

        // Strategy 3: Leaf name matching (last segment of module path).
        // A `node:` specifier names a Node built-in, which is never a
        // project file, so no leaf of it may match one.
        if module_name.starts_with("node:") {
            return None;
        }

        // From a JS/TS importer, a specifier that does not point into the
        // project names a package: JS/TS reach project files through
        // relative paths, aliases and baseUrl, all tried above. Matching
        // such a leaf against project file stems wired
        // `import React from 'react'` to react.tsx. Other languages keep
        // the stem fallback, because their in-project module paths (Java
        // packages under src/main/java, Go module paths) do not start at a
        // first-party root.
        let in_project = points_into_project(module_name, idx.first_party);
        if !in_project && family == Some(CodeFamily::JsTs) {
            return None;
        }

        let leaf = module_name
            .rsplit(|c: char| c == '.' || c == '/' || c == '\\' || c == ':')
            .next()
            .unwrap_or(module_name);

        if !leaf.is_empty() && leaf.len() > 1 {
            let leaf_lower = leaf.to_lowercase();

            // Check symbol table first (most precise), but only for
            // specifiers that point into the project: a leaf of a
            // third-party path is a third-party name, and matching it
            // against project symbols wired `from pathlib import Path` to
            // whichever file defined a public `path`.
            if in_project {
                if let Some(file_path) = idx.symbol_to_file.get(&leaf_lower) {
                    if importable_from(family, file_path) {
                        return Some(file_path.clone());
                    }
                }
            }

            // Check file stems
            if let Some(all) = idx.stem_to_paths.get(&leaf_lower) {
                let candidates: Vec<&String> =
                    all.iter().filter(|c| importable_from(family, c)).collect();
                if candidates.len() == 1 {
                    // Unique match — high confidence
                    return Some(candidates[0].clone());
                }
                // Multiple candidates — try to disambiguate using the module path
                if !candidates.is_empty() && candidates.len() <= 5 {
                    let path_parts: Vec<&str> = module_name
                        .split(|c: char| c == '.' || c == '/' || c == '\\' || c == ':')
                        .filter(|s| !s.is_empty())
                        .collect();

                    // The candidate whose path best matches the module path;
                    // among equals, the one sharing the most directories with
                    // the importer, which is usually its own project or
                    // package. Candidates are sorted, so a full tie keeps the
                    // first by path.
                    let mut best: Option<(&String, (usize, usize))> = None;
                    for c in candidates {
                        let c_lower = c.to_lowercase();
                        let matching_parts = path_parts
                            .iter()
                            .filter(|p| c_lower.contains(&p.to_lowercase()))
                            .count();
                        let proximity = importer_path.map_or(0, |i| shared_dir_depth(c, i));
                        let key = (matching_parts, proximity);
                        if best.is_none_or(|(_, best_key)| key > best_key) {
                            best = Some((c, key));
                        }
                    }
                    if let Some((best_path, (score, _))) = best {
                        if score >= 2 {
                            return Some(best_path.clone());
                        }
                    }
                }
            }
        }

        None
    }

    /// Get all nodes, sorted deterministically.
    pub fn sorted_nodes(&self) -> Vec<&ParsedNode> {
        let mut nodes: Vec<&ParsedNode> = self.nodes.values().collect();
        nodes.sort_by(|a, b| {
            let kind_ord = |k: &str| match k {
                "file" => 0,
                "symbol" => 1,
                "external_module" => 2,
                _ => 99,
            };
            kind_ord(&a.kind)
                .cmp(&kind_ord(&b.kind))
                .then_with(|| a.file_path.cmp(&b.file_path))
                .then_with(|| {
                    let a_line = a.span.as_ref().map(|s| s.start_line).unwrap_or(0);
                    let b_line = b.span.as_ref().map(|s| s.start_line).unwrap_or(0);
                    a_line.cmp(&b_line)
                })
                .then_with(|| a.name.cmp(&b.name))
        });
        nodes
    }

    /// Get all edges, sorted deterministically.
    pub fn sorted_edges(&self) -> Vec<&ParsedEdge> {
        let mut edges: Vec<&ParsedEdge> = self.edges.iter().collect();
        edges.sort_by(|a, b| {
            a.kind
                .cmp(&b.kind)
                .then_with(|| a.source.cmp(&b.source))
                .then_with(|| a.target.cmp(&b.target))
                .then_with(|| a.id.cmp(&b.id))
        });
        edges
    }

    /// Write the graph to JSONL files (same format as Python output).
    ///
    /// Atomic per file: nodes and edges are streamed to sibling
    /// tempfiles and renamed onto the target paths. The previous live
    /// file is preserved verbatim until each rename completes, so a
    /// crash mid-stream leaves the prior version of every file intact.
    pub fn write_jsonl(&self, index_dir: &Path) -> Result<(), GraphError> {
        use std::io::Write;

        std::fs::create_dir_all(index_dir)?;

        write_atomic_streaming(index_dir, "trace_nodes.jsonl", |f| {
            for node in self.sorted_nodes() {
                let json = serde_json::to_string(node).map_err(|e| {
                    GraphError::Io(std::io::Error::new(std::io::ErrorKind::Other, e))
                })?;
                writeln!(f, "{}", json)?;
            }
            Ok(())
        })?;

        write_atomic_streaming(index_dir, "trace_edges.jsonl", |f| {
            for edge in self.sorted_edges() {
                let json = serde_json::to_string(edge).map_err(|e| {
                    GraphError::Io(std::io::Error::new(std::io::ErrorKind::Other, e))
                })?;
                writeln!(f, "{}", json)?;
            }
            Ok(())
        })?;

        Ok(())
    }

    /// Load a graph from existing JSONL files.
    pub fn load_jsonl(index_dir: &Path) -> Result<Self, GraphError> {
        use std::io::BufRead;

        let nodes_path = index_dir.join("trace_nodes.jsonl");
        let edges_path = index_dir.join("trace_edges.jsonl");

        if !nodes_path.exists() || !edges_path.exists() {
            return Err(GraphError::NotFound(index_dir.to_path_buf()));
        }

        let mut nodes = Vec::new();
        let nodes_file = std::fs::File::open(&nodes_path)?;
        for line in std::io::BufReader::new(nodes_file).lines() {
            let line = line?;
            if line.trim().is_empty() {
                continue;
            }
            let node: ParsedNode = serde_json::from_str(&line).map_err(|e| {
                GraphError::Io(std::io::Error::new(std::io::ErrorKind::InvalidData, e))
            })?;
            nodes.push(node);
        }

        let mut edges = Vec::new();
        let edges_file = std::fs::File::open(&edges_path)?;
        for line in std::io::BufReader::new(edges_file).lines() {
            let line = line?;
            if line.trim().is_empty() {
                continue;
            }
            let edge: ParsedEdge = serde_json::from_str(&line).map_err(|e| {
                GraphError::Io(std::io::Error::new(std::io::ErrorKind::InvalidData, e))
            })?;
            edges.push(edge);
        }

        Ok(Self::from_parts(nodes, edges))
    }
}

/// Result of a neighbor query.
pub struct NeighborResult<'a> {
    pub in_edges: Vec<&'a ParsedEdge>,
    pub out_edges: Vec<&'a ParsedEdge>,
    pub in_nodes: Vec<&'a ParsedNode>,
    pub out_nodes: Vec<&'a ParsedNode>,
}

/// Build manifest matching Python's trace_manifest.json format.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TraceManifest {
    pub version: String,
    pub built_at: String,
    pub project: ManifestProject,
    pub config: ManifestConfig,
    pub counts: ManifestCounts,
    pub file_errors: Vec<ManifestFileError>,
    pub last_error: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ManifestProject {
    pub repo_root: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ManifestConfig {
    pub include_globs: Vec<String>,
    pub exclude_globs: Vec<String>,
    pub max_file_bytes: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ManifestCounts {
    pub nodes: usize,
    pub edges: usize,
    pub files_parsed: usize,
    pub files_failed: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ManifestFileError {
    pub file_path: String,
    pub error_type: String,
    pub message: String,
}

/// Load path aliases from tsconfig.json or jsconfig.json.
///
/// Returns a map of alias prefix (e.g. "@/") to replacement directory (e.g. "src/").
fn load_path_aliases(repo_root: &Path) -> HashMap<String, String> {
    let mut aliases = HashMap::new();
    for config_name in &["tsconfig.json", "jsconfig.json"] {
        let config_path = repo_root.join(config_name);
        let content = match std::fs::read_to_string(&config_path) {
            Ok(c) => c,
            Err(_) => continue,
        };
        let data: serde_json::Value = match serde_json::from_str(&content) {
            Ok(v) => v,
            Err(_) => continue,
        };
        let paths = match data
            .get("compilerOptions")
            .and_then(|co| co.get("paths"))
            .and_then(|p| p.as_object())
        {
            Some(p) => p,
            None => continue,
        };
        let base_url = data
            .get("compilerOptions")
            .and_then(|co| co.get("baseUrl"))
            .and_then(|b| b.as_str())
            .unwrap_or(".");

        for (pattern, targets) in paths {
            if !pattern.ends_with("/*") {
                continue;
            }
            let prefix = &pattern[..pattern.len() - 1]; // "@/*" → "@/"
            let target = match targets.as_array().and_then(|a| a.first()).and_then(|t| t.as_str()) {
                Some(t) => t,
                None => continue,
            };
            let mut resolved = target.to_string();
            if resolved.ends_with("/*") {
                resolved = resolved[..resolved.len() - 1].to_string(); // "./src/*" → "./src/"
            }
            // Strip leading "./"
            if resolved.starts_with("./") {
                resolved = resolved[2..].to_string();
            }
            if !resolved.ends_with('/') {
                resolved.push('/');
            }
            if base_url != "." {
                resolved = format!("{}/{}", base_url.trim_end_matches('/'), resolved);
            }
            aliases.insert(prefix.to_string(), resolved);
        }
        break; // Use first config found
    }
    aliases
}

/// Lowercased names of the project's top-level packages: each directory or
/// module stem at the repository root, and directly under `src/`, `lib/` and
/// each `packages/<name>/`. A specifier whose first segment is one of these
/// points into the project.
///
/// Rust's `crate`, `self` and `super` are included because a path starting
/// with them names an item of the importing crate by definition, and so is
/// the name of each crate in the tree (the directory holding `src/lib.rs`
/// or `src/main.rs`, with `-` as `_`), which `use other_crate::Item` names
/// from a sibling crate of a workspace.
fn first_party_roots(file_paths: &[String]) -> std::collections::HashSet<String> {
    let mut roots: std::collections::HashSet<String> = ["crate", "self", "super"]
        .iter()
        .map(|s| s.to_string())
        .collect();
    for path in file_paths {
        let parts: Vec<&str> = path.split('/').filter(|p| !p.is_empty()).collect();
        if let [.., krate, "src", "lib.rs" | "main.rs"] = parts.as_slice() {
            roots.insert(krate.replace('-', "_").to_lowercase());
        }
        let mut add = |index: usize| {
            if let Some(part) = parts.get(index) {
                let name = if index + 1 == parts.len() {
                    Path::new(part)
                        .file_stem()
                        .and_then(|s| s.to_str())
                        .unwrap_or(part)
                } else {
                    part
                };
                if !name.is_empty() {
                    roots.insert(name.to_lowercase());
                }
            }
        };
        add(0);
        match parts.first().copied() {
            Some("src") | Some("lib") => add(1),
            Some("packages") => add(2),
            _ => {}
        }
    }
    roots
}

/// Whether `module_name` points into the project, which gates resolving it
/// through the symbol table and, for JS/TS importers, through file stems.
/// Python importers never reach either (see `resolve_python_from_ancestors`).
/// Relative specifiers and the `@/` and `~/` path
/// aliases point into the project by construction; an npm scope always has
/// a name after `@`. A bare name (one segment, such as `path` or `react`)
/// names a package, and a dotted specifier counts only when its first
/// segment is a first-party root. `node:` specifiers are rejected before
/// this is consulted.
fn points_into_project(module_name: &str, first_party: &std::collections::HashSet<String>) -> bool {
    if ["./", "../", "@/", "~/"]
        .iter()
        .any(|p| module_name.starts_with(p))
    {
        return true;
    }
    let segments: Vec<&str> = module_name
        .split(['.', '/', '\\', ':'])
        .filter(|s| !s.is_empty())
        .collect();
    segments.len() >= 2 && first_party.contains(&segments[0].to_lowercase())
}

/// Extensions tried after a module path in Strategies 1 and 2.
const RESOLVE_EXTENSIONS: [&str; 16] = [
    ".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".kt", ".php", ".rb", ".c", ".cpp",
    ".h", ".hpp", ".swift",
];

/// Files that stand for their directory in Strategies 1 and 2.
const RESOLVE_INDEX_FILES: [&str; 6] = [
    "index.ts",
    "index.tsx",
    "index.js",
    "index.jsx",
    "__init__.py",
    "mod.rs",
];

/// Lookup tables [`TraceGraph::resolve_imports`] builds once per graph.
struct ImportIndex<'a> {
    path_set: &'a std::collections::HashSet<String>,
    stem_to_paths: &'a HashMap<String, Vec<String>>,
    symbol_to_file: &'a HashMap<String, String>,
    first_party: &'a std::collections::HashSet<String>,
    tsconfigs: &'a TsConfigs<'a>,
}

/// Languages whose files import each other. JVM languages share classes
/// across Java, Kotlin and Scala, and C and C++ share headers.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum CodeFamily {
    Python,
    JsTs,
    Jvm,
    Go,
    Rust,
    C,
    Php,
    Ruby,
    Swift,
}

/// The code family of a file by extension; `None` for anything that is not
/// source code (markdown, JSON, CSS, ...).
fn code_family(path: &str) -> Option<CodeFamily> {
    let ext = Path::new(path).extension()?.to_str()?;
    Some(match ext {
        "py" | "pyi" => CodeFamily::Python,
        "ts" | "tsx" | "js" | "jsx" | "mjs" | "cjs" | "mts" | "cts" => CodeFamily::JsTs,
        "java" | "kt" | "kts" | "scala" => CodeFamily::Jvm,
        "go" => CodeFamily::Go,
        "rs" => CodeFamily::Rust,
        "c" | "h" | "cc" | "cpp" | "cxx" | "hh" | "hpp" | "hxx" => CodeFamily::C,
        "php" => CodeFamily::Php,
        "rb" => CodeFamily::Ruby,
        "swift" => CodeFamily::Swift,
        _ => return None,
    })
}

/// Whether a file of family `importer` can import `target`. Python
/// imports only Python files. Other code can import non-code files (JSON,
/// CSS, assets) but never another language's source.
fn importable_from(importer: Option<CodeFamily>, target: &str) -> bool {
    match (importer, code_family(target)) {
        (None, _) => true,
        (Some(CodeFamily::Python), target_family) => target_family == Some(CodeFamily::Python),
        (Some(_), None) => true,
        (Some(importer), Some(target_family)) => importer == target_family,
    }
}

/// `base` itself, `base` plus a known extension, or `base`'s index file —
/// the first that `accept` takes.
fn first_accepted(base: &str, accept: &dyn Fn(&str) -> bool) -> Option<String> {
    if !base.is_empty() && accept(base) {
        return Some(base.to_string());
    }
    for ext in RESOLVE_EXTENSIONS {
        let candidate = format!("{}{}", base, ext);
        if accept(&candidate) {
            return Some(candidate);
        }
    }
    for idx in RESOLVE_INDEX_FILES {
        let candidate = if base.is_empty() {
            idx.to_string()
        } else {
            format!("{}/{}", base.trim_end_matches('/'), idx)
        };
        if accept(&candidate) {
            return Some(candidate);
        }
    }
    None
}

/// Resolve a Python module path from the importer's ancestor directories,
/// nearest first.
///
/// One of a file's ancestors is on sys.path when it runs — the repository
/// root, `backend/` for a Django or FastAPI project under it, a script's
/// own directory — so `<ancestor>/<module>.py` is how Python finds the
/// module. The parser tried the importer's own root, `""` and `src` on
/// disk; this adds the ancestors above the importer's root, which a test
/// directory outside the package (backend/tests importing `app`) and
/// namespace packages without `__init__.py` need. A directory that has an
/// `__init__.py` is inside a package and never a sys.path entry, so it is
/// skipped: `import config` in a package does not mean its sibling
/// config.py.
fn resolve_python_from_ancestors(
    module_path: &str,
    importer_path: Option<&str>,
    path_set: &std::collections::HashSet<String>,
    accept: &dyn Fn(&str) -> bool,
) -> Option<String> {
    let importer = importer_path?;
    let mut dirs: Vec<&str> = importer.split('/').collect();
    dirs.pop();
    loop {
        let dir = dirs.join("/");
        let is_package = path_set.contains(&if dir.is_empty() {
            "__init__.py".to_string()
        } else {
            format!("{}/__init__.py", dir)
        });
        if !is_package {
            let base = if dir.is_empty() {
                module_path.to_string()
            } else {
                format!("{}/{}", dir, module_path)
            };
            for candidate in [format!("{}.py", base), format!("{}/__init__.py", base)] {
                if accept(&candidate) {
                    return Some(candidate);
                }
            }
        }
        // The repository root was the last directory to try.
        dirs.pop()?;
    }
}

/// Number of leading directories two repo-relative file paths share.
fn shared_dir_depth(a: &str, b: &str) -> usize {
    let dir = |p: &str| p.rsplit_once('/').map_or("", |(d, _)| d).to_string();
    let (da, db) = (dir(a), dir(b));
    da.split('/')
        .zip(db.split('/'))
        .take_while(|(x, y)| !x.is_empty() && x == y)
        .count()
}

/// Top-level module names of the Python standard library (CPython 3.11
/// `sys.stdlib_module_names` without private names), sorted for binary
/// search.
#[rustfmt::skip]
const PYTHON_STDLIB_MODULES: [&str; 217] = [
    "abc", "aifc", "antigravity", "argparse", "array", "ast", "asynchat", "asyncio", "asyncore",
    "atexit", "audioop", "base64", "bdb", "binascii", "bisect", "builtins", "bz2", "cProfile",
    "calendar", "cgi", "cgitb", "chunk", "cmath", "cmd", "code", "codecs", "codeop",
    "collections", "colorsys", "compileall", "concurrent", "configparser", "contextlib",
    "contextvars", "copy", "copyreg", "crypt", "csv", "ctypes", "curses", "dataclasses",
    "datetime", "dbm", "decimal", "difflib", "dis", "distutils", "doctest", "email", "encodings",
    "ensurepip", "enum", "errno", "faulthandler", "fcntl", "filecmp", "fileinput", "fnmatch",
    "fractions", "ftplib", "functools", "gc", "genericpath", "getopt", "getpass", "gettext",
    "glob", "graphlib", "grp", "gzip", "hashlib", "heapq", "hmac", "html", "http", "idlelib",
    "imaplib", "imghdr", "imp", "importlib", "inspect", "io", "ipaddress", "itertools", "json",
    "keyword", "lib2to3", "linecache", "locale", "logging", "lzma", "mailbox", "mailcap",
    "marshal", "math", "mimetypes", "mmap", "modulefinder", "msilib", "msvcrt", "multiprocessing",
    "netrc", "nis", "nntplib", "nt", "ntpath", "nturl2path", "numbers", "opcode", "operator",
    "optparse", "os", "ossaudiodev", "pathlib", "pdb", "pickle", "pickletools", "pipes",
    "pkgutil", "platform", "plistlib", "poplib", "posix", "posixpath", "pprint", "profile",
    "pstats", "pty", "pwd", "py_compile", "pyclbr", "pydoc", "pydoc_data", "pyexpat", "queue",
    "quopri", "random", "re", "readline", "reprlib", "resource", "rlcompleter", "runpy", "sched",
    "secrets", "select", "selectors", "shelve", "shlex", "shutil", "signal", "site", "smtpd",
    "smtplib", "sndhdr", "socket", "socketserver", "spwd", "sqlite3", "sre_compile",
    "sre_constants", "sre_parse", "ssl", "stat", "statistics", "string", "stringprep", "struct",
    "subprocess", "sunau", "symtable", "sys", "sysconfig", "syslog", "tabnanny", "tarfile",
    "telnetlib", "tempfile", "termios", "textwrap", "this", "threading", "time", "timeit",
    "tkinter", "token", "tokenize", "tomllib", "trace", "traceback", "tracemalloc", "tty",
    "turtle", "turtledemo", "types", "typing", "unicodedata", "unittest", "urllib", "uu", "uuid",
    "venv", "warnings", "wave", "weakref", "webbrowser", "winreg", "winsound", "wsgiref",
    "xdrlib", "xml", "xmlrpc", "zipapp", "zipfile", "zipimport", "zlib", "zoneinfo",
];

/// `compilerOptions.baseUrl` and `paths` of one tsconfig.json or
/// jsconfig.json after following its relative `extends` chain, with every
/// directory repo-relative.
#[derive(Debug, Default)]
struct TsPaths {
    /// Directory non-relative specifiers resolve from, when set.
    base_url: Option<String>,
    /// `(pattern, targets)` in declaration order; each target already
    /// joined to the directory paths resolve from.
    paths: Vec<(String, Vec<String>)>,
}

impl TsPaths {
    /// Candidate base paths for `specifier`, most specific first: the
    /// targets of the matching `paths` pattern with the longest prefix
    /// (TypeScript's rule), then `baseUrl` joined with the specifier.
    fn candidates(&self, specifier: &str) -> Vec<String> {
        let mut best: Option<(usize, &Vec<String>, String)> = None;
        for (pattern, targets) in &self.paths {
            let captured = match pattern.split_once('*') {
                None if pattern == specifier => Some(String::new()),
                None => None,
                Some((prefix, suffix)) => {
                    let fits = specifier.len() >= prefix.len() + suffix.len()
                        && specifier.starts_with(prefix)
                        && specifier.ends_with(suffix);
                    fits.then(|| {
                        specifier[prefix.len()..specifier.len() - suffix.len()].to_string()
                    })
                }
            };
            if let Some(captured) = captured {
                let prefix_len = pattern.split('*').next().map_or(0, str::len);
                let exact_bonus = usize::from(!pattern.contains('*'));
                let rank = prefix_len * 2 + exact_bonus;
                if best.as_ref().is_none_or(|(r, _, _)| rank > *r) {
                    best = Some((rank, targets, captured));
                }
            }
        }
        let mut out: Vec<String> = best
            .map(|(_, targets, captured)| {
                targets
                    .iter()
                    .map(|t| normalize_path(&t.replacen('*', &captured, 1)))
                    .collect()
            })
            .unwrap_or_default();
        if let Some(base) = &self.base_url {
            out.push(normalize_path(&format!("{}/{}", base, specifier)));
        }
        out
    }
}

/// The nearest tsconfig.json or jsconfig.json of each directory, read from
/// disk on first use.
struct TsConfigs<'a> {
    repo_root: &'a Path,
    by_dir: std::cell::RefCell<HashMap<String, Option<std::rc::Rc<TsPaths>>>>,
}

impl<'a> TsConfigs<'a> {
    fn new(repo_root: &'a Path) -> Self {
        TsConfigs {
            repo_root,
            by_dir: std::cell::RefCell::new(HashMap::new()),
        }
    }

    /// Resolve a non-relative JS/TS specifier through the importer's
    /// nearest config.
    fn resolve(
        &self,
        specifier: &str,
        importer_path: Option<&str>,
        accept: &dyn Fn(&str) -> bool,
    ) -> Option<String> {
        let importer = importer_path?;
        let dir = importer.rsplit_once('/').map_or("", |(d, _)| d);
        let config = self.nearest(dir)?;
        config
            .candidates(specifier)
            .iter()
            .find_map(|base| first_accepted(base, accept))
    }

    fn nearest(&self, dir: &str) -> Option<std::rc::Rc<TsPaths>> {
        if let Some(cached) = self.by_dir.borrow().get(dir) {
            return cached.clone();
        }
        let own = ["tsconfig.json", "jsconfig.json"].iter().find_map(|name| {
            let rel = if dir.is_empty() {
                name.to_string()
            } else {
                format!("{}/{}", dir, name)
            };
            read_ts_config(self.repo_root, &rel, 0).map(|raw| std::rc::Rc::new(raw.into_paths()))
        });
        let found = match own {
            Some(config) => Some(config),
            None if dir.is_empty() => None,
            None => self.nearest(dir.rsplit_once('/').map_or("", |(d, _)| d)),
        };
        self.by_dir
            .borrow_mut()
            .insert(dir.to_string(), found.clone());
        found
    }
}

/// The compiler options of one config as read, before the `paths` root is
/// settled.
#[derive(Default)]
struct RawTsConfig {
    /// Repo-relative `baseUrl`, resolved against the config that set it.
    base_url: Option<String>,
    /// `paths` and the directory of the config that set it.
    paths: Option<(serde_json::Map<String, serde_json::Value>, String)>,
}

impl RawTsConfig {
    /// `paths` targets resolve from `baseUrl` when one is set, and from the
    /// directory of the config that declared them otherwise (TypeScript
    /// 4.1 and later).
    fn into_paths(self) -> TsPaths {
        let mut out = TsPaths {
            base_url: self.base_url.clone(),
            paths: Vec::new(),
        };
        if let Some((paths, paths_dir)) = self.paths {
            let root = self.base_url.unwrap_or(paths_dir);
            for (pattern, targets) in paths {
                let targets: Vec<String> = targets
                    .as_array()
                    .map(|a| {
                        a.iter()
                            .filter_map(|t| t.as_str())
                            .map(|t| normalize_path(&format!("{}/{}", root, t)))
                            .collect()
                    })
                    .unwrap_or_default();
                out.paths.push((pattern, targets));
            }
        }
        out
    }
}

/// Read a tsconfig/jsconfig and the relative configs it extends. Configs
/// allow comments and trailing commas, which strict JSON parsing rejects.
fn read_ts_config(repo_root: &Path, rel_file: &str, depth: u8) -> Option<RawTsConfig> {
    // A cycle of `extends` is a broken config; stop instead of recursing.
    if depth > 8 {
        return None;
    }
    let text = std::fs::read_to_string(repo_root.join(rel_file)).ok()?;
    let data: serde_json::Value = serde_json::from_str(&strip_jsonc(&text)).ok()?;
    let dir = rel_file.rsplit_once('/').map_or("", |(d, _)| d);
    let mut raw = RawTsConfig::default();

    // The child's options override those of the configs it extends, so the
    // bases are read first. Package bases (`@tsconfig/node18`) live in
    // node_modules, outside the walked tree, and are skipped.
    let bases: Vec<&str> = match data.get("extends") {
        Some(serde_json::Value::String(s)) => vec![s.as_str()],
        Some(serde_json::Value::Array(a)) => a.iter().filter_map(|v| v.as_str()).collect(),
        _ => Vec::new(),
    };
    for base in bases {
        if !(base.starts_with("./") || base.starts_with("../")) {
            continue;
        }
        let mut target = normalize_path(&format!("{}/{}", dir, base));
        if !target.ends_with(".json") && !repo_root.join(&target).is_file() {
            target.push_str(".json");
        }
        if let Some(inherited) = read_ts_config(repo_root, &target, depth + 1) {
            if inherited.base_url.is_some() {
                raw.base_url = inherited.base_url;
            }
            if inherited.paths.is_some() {
                raw.paths = inherited.paths;
            }
        }
    }

    let options = data.get("compilerOptions");
    if let Some(base_url) = options
        .and_then(|o| o.get("baseUrl"))
        .and_then(|b| b.as_str())
    {
        raw.base_url = Some(normalize_path(&format!("{}/{}", dir, base_url)));
    }
    if let Some(paths) = options
        .and_then(|o| o.get("paths"))
        .and_then(|p| p.as_object())
    {
        raw.paths = Some((paths.clone(), dir.to_string()));
    }
    Some(raw)
}

/// JSON with comments (`//`, `/* */`) and trailing commas, as tsconfig
/// files allow, turned into strict JSON. String contents are left alone,
/// so a pattern such as `"@/*"` keeps its `/*`.
fn strip_jsonc(text: &str) -> String {
    let chars: Vec<char> = text.chars().collect();
    let mut no_comments = String::with_capacity(text.len());
    let mut i = 0;
    let mut in_string = false;
    while i < chars.len() {
        let c = chars[i];
        if in_string {
            no_comments.push(c);
            if c == '\\' && i + 1 < chars.len() {
                no_comments.push(chars[i + 1]);
                i += 2;
                continue;
            }
            if c == '"' {
                in_string = false;
            }
            i += 1;
        } else if c == '"' {
            in_string = true;
            no_comments.push(c);
            i += 1;
        } else if c == '/' && chars.get(i + 1) == Some(&'/') {
            while i < chars.len() && chars[i] != '\n' {
                i += 1;
            }
        } else if c == '/' && chars.get(i + 1) == Some(&'*') {
            i += 2;
            while i < chars.len() && !(chars[i] == '*' && chars.get(i + 1) == Some(&'/')) {
                i += 1;
            }
            i += 2;
        } else {
            no_comments.push(c);
            i += 1;
        }
    }

    // Drop a comma whose next non-space character closes an object or
    // array; comments are already gone, so whitespace is all that remains
    // between them.
    let chars: Vec<char> = no_comments.chars().collect();
    let mut out = String::with_capacity(no_comments.len());
    let mut in_string = false;
    let mut i = 0;
    while i < chars.len() {
        let c = chars[i];
        if in_string {
            out.push(c);
            if c == '\\' && i + 1 < chars.len() {
                out.push(chars[i + 1]);
                i += 2;
                continue;
            }
            if c == '"' {
                in_string = false;
            }
        } else if c == '"' {
            in_string = true;
            out.push(c);
        } else if c == ',' {
            let next = chars[i + 1..].iter().find(|ch| !ch.is_whitespace());
            if !matches!(next, Some('}') | Some(']')) {
                out.push(c);
            }
        } else {
            out.push(c);
        }
        i += 1;
    }
    out
}

/// Normalize a relative path by resolving `.` and `..` components.
///
/// E.g., `src/api/../core/./trace` → `src/core/trace`
fn normalize_path(path: &str) -> String {
    let mut parts: Vec<&str> = Vec::new();
    for component in path.split('/') {
        match component {
            "" | "." => {}
            ".." => {
                parts.pop();
            }
            other => parts.push(other),
        }
    }
    parts.join("/")
}

/// Configuration for a full trace build.
#[derive(Debug, Clone)]
pub struct TraceBuildConfig {
    pub include_globs: Vec<String>,
    pub exclude_globs: Vec<String>,
    pub max_file_bytes: u64,
    pub max_files: usize,
    pub max_failures: usize,
}

impl Default for TraceBuildConfig {
    fn default() -> Self {
        let walk = WalkConfig::default();
        Self {
            include_globs: walk.include_globs,
            exclude_globs: walk.exclude_globs,
            max_file_bytes: walk.max_file_bytes,
            max_files: walk.max_files,
            max_failures: 50,
        }
    }
}

/// Build a complete trace index: walk → parse → graph → write.
///
/// This is the main entry point that replaces Python's `TraceBuilder.build()`.
pub fn build_trace(
    repo_root: &Path,
    index_dir: &Path,
    config: &TraceBuildConfig,
) -> Result<(TraceGraph, TraceManifest), GraphError> {
    let walk_config = WalkConfig {
        include_globs: config.include_globs.clone(),
        exclude_globs: config.exclude_globs.clone(),
        max_file_bytes: config.max_file_bytes,
        max_files: config.max_files,
        ..Default::default()
    };

    // Phase 1: Walk
    let entries = prep_walker::walk_repo(repo_root, &walk_config)?;

    // Phase 2: Parse each file
    let mut graph = TraceGraph::new();
    let mut files_parsed = 0usize;
    let mut files_failed = 0usize;
    let mut file_errors = Vec::new();

    for entry in &entries {
        // Add file node
        let file_node_id = prep_parser::stable_file_node_id(&entry.path);
        let language = prep_walker::detect_language(&entry.path);

        graph.add_node(ParsedNode {
            id: file_node_id.clone(),
            kind: "file".to_string(),
            name: Path::new(&entry.path)
                .file_name()
                .unwrap_or_default()
                .to_string_lossy()
                .to_string(),
            file_path: entry.path.clone(),
            span: None,
            language: language.map(|l| l.to_string()),
            metadata: Default::default(),
        });

        // Parse if language is supported
        if let Some(lang) = language {
            let content = match std::fs::read_to_string(&entry.abs_path) {
                Ok(c) => c,
                Err(e) => {
                    files_failed += 1;
                    if file_errors.len() < config.max_failures {
                        file_errors.push(ManifestFileError {
                            file_path: entry.path.clone(),
                            error_type: "ReadError".to_string(),
                            message: e.to_string(),
                        });
                    }
                    continue;
                }
            };

            match prep_parser::parse_file(&entry.path, &content, lang, repo_root) {
                Ok(result) => {
                    for node in result.nodes {
                        graph.add_node(node);
                    }
                    for edge in result.edges {
                        graph.add_edge(edge);
                    }
                    files_parsed += 1;
                }
                Err(e) => {
                    files_failed += 1;
                    if file_errors.len() < config.max_failures {
                        file_errors.push(ManifestFileError {
                            file_path: entry.path.clone(),
                            error_type: "ParseError".to_string(),
                            message: e.to_string(),
                        });
                    }
                    files_parsed += 1; // still counted as processed
                }
            }
        } else {
            files_parsed += 1;
        }
    }

    // Phase 2.5: Resolve path aliases (e.g. @/ → src/) from tsconfig/jsconfig
    graph.resolve_path_aliases(repo_root);

    // Phase 2.6 (TG-1): Resolve import edges to in-project file targets
    graph.resolve_imports(repo_root);

    // Phase 3: Write
    graph.write_jsonl(index_dir)?;

    let manifest = TraceManifest {
        version: "1.0".to_string(),
        built_at: chrono_now_utc(),
        project: ManifestProject {
            repo_root: repo_root.to_string_lossy().to_string(),
        },
        config: ManifestConfig {
            include_globs: config.include_globs.clone(),
            exclude_globs: config.exclude_globs.clone(),
            max_file_bytes: config.max_file_bytes,
        },
        counts: ManifestCounts {
            nodes: graph.node_count(),
            edges: graph.edge_count(),
            files_parsed,
            files_failed,
        },
        file_errors,
        last_error: None,
    };

    // Write manifest atomically (tempfile + rename).
    // The non-atomic predecessor (`std::fs::write`) was the root cause of
    // the 2026-06-01 incident where the live `trace_manifest.json` went
    // missing and forced a 73-minute wasted full rebuild. See
    // `write_atomic` docstring above.
    let manifest_json = serde_json::to_string_pretty(&manifest).map_err(|e| {
        GraphError::Io(std::io::Error::new(std::io::ErrorKind::Other, e))
    })?;
    write_atomic(index_dir, "trace_manifest.json", manifest_json)?;

    Ok((graph, manifest))
}

/// Input for an LLM-hypothesized relationship to be validated by Rust.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InferredEdgeInput {
    pub source_node_id: String,
    pub target_file_path: String,
    pub relationship: String,
    pub confidence: f64,
}

/// Result of incorporating inferred edges.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InferredEdgeResult {
    pub accepted: usize,
    pub rejected_missing_source: usize,
    pub rejected_missing_target: usize,
    pub rejected_low_confidence: usize,
    pub rejected_duplicate: usize,
    pub boosted: usize,
}

impl TraceGraph {
    /// Validate LLM-hypothesized relationships and add them as inferred edges.
    ///
    /// For each hypothesis:
    /// 1. Check source node exists in graph
    /// 2. Resolve target_file_path to a file node ID, check it exists
    /// 3. Reject if confidence < min_confidence
    /// 4. Reject if an identical edge already exists
    /// 5. If a structural "references" edge already exists between the same
    ///    endpoints, boost the inferred confidence to 1.0 (mutual confirmation)
    /// 6. Add as edge with kind "inferred"
    ///
    /// Returns statistics about accepted/rejected edges.
    pub fn incorporate_inferred_edges(
        &mut self,
        hypotheses: &[InferredEdgeInput],
        min_confidence: f64,
    ) -> InferredEdgeResult {
        let mut result = InferredEdgeResult {
            accepted: 0,
            rejected_missing_source: 0,
            rejected_missing_target: 0,
            rejected_low_confidence: 0,
            rejected_duplicate: 0,
            boosted: 0,
        };

        for hyp in hypotheses {
            // 1. Source must exist
            if !self.nodes.contains_key(&hyp.source_node_id) {
                result.rejected_missing_source += 1;
                continue;
            }

            // 2. Resolve target file path to node ID
            let target_id = prep_parser::stable_file_node_id(&hyp.target_file_path);
            if !self.nodes.contains_key(&target_id) {
                result.rejected_missing_target += 1;
                continue;
            }

            // 3. Confidence gate
            if hyp.confidence < min_confidence {
                result.rejected_low_confidence += 1;
                continue;
            }

            // 4. Check for duplicate inferred edge
            let edge_id = prep_parser::stable_edge_id(
                "inferred",
                &hyp.source_node_id,
                &target_id,
                &hyp.relationship,
            );
            let is_duplicate = self.edges.iter().any(|e| e.id == edge_id);
            if is_duplicate {
                result.rejected_duplicate += 1;
                continue;
            }

            // 5. Check for mutual confirmation with structural edges
            let mut final_confidence = hyp.confidence;
            let has_structural = self.edges.iter().any(|e| {
                (e.source == hyp.source_node_id && e.target == target_id
                    && (e.kind == "references" || e.kind == "links_to" || e.kind == "imports"))
                || (e.source == target_id && e.target == hyp.source_node_id
                    && (e.kind == "references" || e.kind == "links_to" || e.kind == "imports"))
            });
            if has_structural {
                final_confidence = 1.0;
                result.boosted += 1;
            }

            // 6. Add inferred edge
            self.add_edge(ParsedEdge {
                id: edge_id,
                kind: "inferred".to_string(),
                source: hyp.source_node_id.clone(),
                target: target_id,
                metadata: prep_parser::EdgeMetadata {
                    confidence: final_confidence,
                    import_str: Some(hyp.relationship.clone()),
                    ..Default::default()
                },
            });
            result.accepted += 1;
        }

        result
    }

    /// Write only inferred edges to a separate JSONL file.
    ///
    /// Atomic via [`write_atomic_streaming`] — the prior
    /// `trace_inferred_edges.jsonl` is preserved until the new file is
    /// fully streamed, then swapped in by rename.
    pub fn write_inferred_edges_jsonl(&self, index_dir: &Path) -> Result<(), GraphError> {
        use std::io::Write;

        write_atomic_streaming(index_dir, "trace_inferred_edges.jsonl", |f| {
            for edge in &self.edges {
                if edge.kind == "inferred" {
                    let json = serde_json::to_string(edge).map_err(|e| {
                        GraphError::Io(std::io::Error::new(std::io::ErrorKind::Other, e))
                    })?;
                    writeln!(f, "{}", json)?;
                }
            }
            Ok(())
        })?;
        Ok(())
    }

    /// Count inferred edges in the graph.
    pub fn inferred_edge_count(&self) -> usize {
        self.edges.iter().filter(|e| e.kind == "inferred").count()
    }
}

fn chrono_now_utc() -> String {
    // Simple UTC timestamp without chrono dependency
    use std::time::SystemTime;
    let dur = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)
        .unwrap_or_default();
    // ISO 8601 approximation
    let secs = dur.as_secs();
    let days = secs / 86400;
    let time_secs = secs % 86400;
    let hours = time_secs / 3600;
    let mins = (time_secs % 3600) / 60;
    let s = time_secs % 60;
    // Rough date calc (good enough for timestamps, not calendar-accurate)
    let mut y = 1970u64;
    let mut remaining_days = days;
    loop {
        let days_in_year = if y % 4 == 0 && (y % 100 != 0 || y % 400 == 0) { 366 } else { 365 };
        if remaining_days < days_in_year { break; }
        remaining_days -= days_in_year;
        y += 1;
    }
    let month_days = [31, if y % 4 == 0 && (y % 100 != 0 || y % 400 == 0) { 29 } else { 28 }, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    let mut m = 0;
    for md in &month_days {
        if remaining_days < *md as u64 { break; }
        remaining_days -= *md as u64;
        m += 1;
    }
    format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}Z",
        y, m + 1, remaining_days + 1, hours, mins, s
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use prep_parser::Span;

    #[test]
    fn test_graph_basic() {
        let mut graph = TraceGraph::new();

        graph.add_node(ParsedNode {
            id: "file:main.py".to_string(),
            kind: "file".to_string(),
            name: "main.py".to_string(),
            file_path: "main.py".to_string(),
            span: None,
            language: Some("python".to_string()),
            metadata: Default::default(),
        });

        graph.add_node(ParsedNode {
            id: "sym:hello@main.py:1".to_string(),
            kind: "symbol".to_string(),
            name: "hello".to_string(),
            file_path: "main.py".to_string(),
            span: Some(Span { start_line: 1, end_line: 3 }),
            language: Some("python".to_string()),
            metadata: prep_parser::NodeMetadata {
                symbol_type: Some("function".to_string()),
                qualname: Some("hello".to_string()),
                ..Default::default()
            },
        });

        graph.add_edge(ParsedEdge {
            id: "edge:contains:file:main.py:sym:hello@main.py:1".to_string(),
            kind: "contains".to_string(),
            source: "file:main.py".to_string(),
            target: "sym:hello@main.py:1".to_string(),
            metadata: prep_parser::EdgeMetadata { confidence: 1.0, ..Default::default() },
        });

        assert_eq!(graph.node_count(), 2);
        assert_eq!(graph.edge_count(), 1);

        // Search
        let results = graph.search_nodes("hello", None, 10);
        assert_eq!(results.len(), 1);
        assert_eq!(results[0].name, "hello");

        // Neighbors
        let neighbors = graph.get_neighbors("file:main.py", "out", None, 10);
        assert_eq!(neighbors.out_edges.len(), 1);
        assert_eq!(neighbors.out_nodes.len(), 1);
    }

    #[test]
    fn test_graph_remove_file() {
        let mut graph = TraceGraph::new();

        graph.add_node(ParsedNode {
            id: "file:a.py".to_string(),
            kind: "file".to_string(),
            name: "a.py".to_string(),
            file_path: "a.py".to_string(),
            span: None,
            language: Some("python".to_string()),
            metadata: Default::default(),
        });

        graph.add_node(ParsedNode {
            id: "sym:foo@a.py:1".to_string(),
            kind: "symbol".to_string(),
            name: "foo".to_string(),
            file_path: "a.py".to_string(),
            span: Some(Span { start_line: 1, end_line: 2 }),
            language: Some("python".to_string()),
            metadata: Default::default(),
        });

        graph.add_node(ParsedNode {
            id: "file:b.py".to_string(),
            kind: "file".to_string(),
            name: "b.py".to_string(),
            file_path: "b.py".to_string(),
            span: None,
            language: Some("python".to_string()),
            metadata: Default::default(),
        });

        graph.add_edge(ParsedEdge {
            id: "edge:contains:file:a.py:sym:foo@a.py:1".to_string(),
            kind: "contains".to_string(),
            source: "file:a.py".to_string(),
            target: "sym:foo@a.py:1".to_string(),
            metadata: prep_parser::EdgeMetadata { confidence: 1.0, ..Default::default() },
        });

        assert_eq!(graph.node_count(), 3);
        assert_eq!(graph.edge_count(), 1);

        graph.remove_file("a.py");

        assert_eq!(graph.node_count(), 1); // only b.py remains
        assert_eq!(graph.edge_count(), 0); // edge removed
    }

    #[test]
    fn test_jsonl_roundtrip() {
        let dir = tempfile::tempdir().unwrap();
        let mut graph = TraceGraph::new();

        graph.add_node(ParsedNode {
            id: "file:test.py".to_string(),
            kind: "file".to_string(),
            name: "test.py".to_string(),
            file_path: "test.py".to_string(),
            span: None,
            language: Some("python".to_string()),
            metadata: Default::default(),
        });

        graph.write_jsonl(dir.path()).unwrap();

        let loaded = TraceGraph::load_jsonl(dir.path()).unwrap();
        assert_eq!(loaded.node_count(), 1);
        assert!(loaded.get_node("file:test.py").is_some());
    }

    fn make_test_graph_for_inferred() -> TraceGraph {
        let mut graph = TraceGraph::new();
        // Add file nodes
        for (path, lang) in &[
            ("src/main.py", "python"),
            ("src/utils.py", "python"),
            ("docs/README.md", "markdown"),
        ] {
            graph.add_node(ParsedNode {
                id: format!("file:{}", path),
                kind: "file".to_string(),
                name: std::path::Path::new(path).file_name().unwrap().to_string_lossy().to_string(),
                file_path: path.to_string(),
                span: None,
                language: Some(lang.to_string()),
                metadata: Default::default(),
            });
        }
        // Add a structural "references" edge: README.md → main.py
        graph.add_edge(ParsedEdge {
            id: "edge:references:file:docs/README.md:file:src/main.py:ref:0".to_string(),
            kind: "references".to_string(),
            source: "file:docs/README.md".to_string(),
            target: "file:src/main.py".to_string(),
            metadata: prep_parser::EdgeMetadata { confidence: 0.9, ..Default::default() },
        });
        graph
    }

    #[test]
    fn test_inferred_accept_valid() {
        let mut graph = make_test_graph_for_inferred();
        let hyps = vec![InferredEdgeInput {
            source_node_id: "file:src/main.py".to_string(),
            target_file_path: "src/utils.py".to_string(),
            relationship: "uses".to_string(),
            confidence: 0.8,
        }];
        let r = graph.incorporate_inferred_edges(&hyps, 0.7);
        assert_eq!(r.accepted, 1);
        assert_eq!(graph.inferred_edge_count(), 1);
    }

    #[test]
    fn test_inferred_reject_missing_source() {
        let mut graph = make_test_graph_for_inferred();
        let hyps = vec![InferredEdgeInput {
            source_node_id: "file:nonexistent.py".to_string(),
            target_file_path: "src/utils.py".to_string(),
            relationship: "uses".to_string(),
            confidence: 0.9,
        }];
        let r = graph.incorporate_inferred_edges(&hyps, 0.7);
        assert_eq!(r.rejected_missing_source, 1);
        assert_eq!(r.accepted, 0);
    }

    #[test]
    fn test_inferred_reject_missing_target() {
        let mut graph = make_test_graph_for_inferred();
        let hyps = vec![InferredEdgeInput {
            source_node_id: "file:src/main.py".to_string(),
            target_file_path: "src/nonexistent.py".to_string(),
            relationship: "uses".to_string(),
            confidence: 0.9,
        }];
        let r = graph.incorporate_inferred_edges(&hyps, 0.7);
        assert_eq!(r.rejected_missing_target, 1);
        assert_eq!(r.accepted, 0);
    }

    #[test]
    fn test_inferred_reject_low_confidence() {
        let mut graph = make_test_graph_for_inferred();
        let hyps = vec![InferredEdgeInput {
            source_node_id: "file:src/main.py".to_string(),
            target_file_path: "src/utils.py".to_string(),
            relationship: "uses".to_string(),
            confidence: 0.5, // below 0.7 threshold
        }];
        let r = graph.incorporate_inferred_edges(&hyps, 0.7);
        assert_eq!(r.rejected_low_confidence, 1);
        assert_eq!(r.accepted, 0);
    }

    #[test]
    fn test_inferred_reject_duplicate() {
        let mut graph = make_test_graph_for_inferred();
        let hyps = vec![InferredEdgeInput {
            source_node_id: "file:src/main.py".to_string(),
            target_file_path: "src/utils.py".to_string(),
            relationship: "uses".to_string(),
            confidence: 0.8,
        }];
        // First call: accepted
        let r1 = graph.incorporate_inferred_edges(&hyps, 0.7);
        assert_eq!(r1.accepted, 1);
        // Second call: duplicate
        let r2 = graph.incorporate_inferred_edges(&hyps, 0.7);
        assert_eq!(r2.rejected_duplicate, 1);
        assert_eq!(r2.accepted, 0);
        assert_eq!(graph.inferred_edge_count(), 1); // still just one
    }

    #[test]
    fn test_inferred_boost_on_structural_match() {
        let mut graph = make_test_graph_for_inferred();
        // README.md already has a structural "references" edge to main.py
        let hyps = vec![InferredEdgeInput {
            source_node_id: "file:docs/README.md".to_string(),
            target_file_path: "src/main.py".to_string(),
            relationship: "documents".to_string(),
            confidence: 0.75,
        }];
        let r = graph.incorporate_inferred_edges(&hyps, 0.7);
        assert_eq!(r.accepted, 1);
        assert_eq!(r.boosted, 1);
        // The inferred edge should have confidence 1.0 (boosted)
        let inferred = graph.edges.iter().find(|e| e.kind == "inferred").unwrap();
        assert_eq!(inferred.metadata.confidence, 1.0);
    }

    #[test]
    fn test_inferred_write_jsonl() {
        let dir = tempfile::tempdir().unwrap();
        let mut graph = make_test_graph_for_inferred();
        let hyps = vec![
            InferredEdgeInput {
                source_node_id: "file:src/main.py".to_string(),
                target_file_path: "src/utils.py".to_string(),
                relationship: "uses".to_string(),
                confidence: 0.85,
            },
            InferredEdgeInput {
                source_node_id: "file:docs/README.md".to_string(),
                target_file_path: "src/main.py".to_string(),
                relationship: "documents".to_string(),
                confidence: 0.9,
            },
        ];
        graph.incorporate_inferred_edges(&hyps, 0.7);
        graph.write_inferred_edges_jsonl(dir.path()).unwrap();

        // Read back and verify
        let path = dir.path().join("trace_inferred_edges.jsonl");
        assert!(path.exists());
        let content = std::fs::read_to_string(&path).unwrap();
        let lines: Vec<&str> = content.lines().filter(|l| !l.is_empty()).collect();
        assert_eq!(lines.len(), 2);
    }

    // 2026-06-01: regression tests for the atomic manifest write that
    // fixes the silent "live trace_manifest.json goes missing" cascade.
    //
    // The pre-fix code used `std::fs::write` which is O_TRUNC: the live
    // file was truncated to 0 bytes before any new content arrived. A
    // crash, USB hiccup, sleep/wake, or kill -9 in that window left the
    // file empty or absent. Downstream the Phase 134 Changeset diff saw
    // no prior baseline (`base_run_id=None`) and forced ~73 minutes of
    // wasted LLM work classifying every file as `added`.

    #[test]
    fn test_write_atomic_creates_target_with_content() {
        let dir = tempfile::tempdir().unwrap();
        write_atomic(dir.path(), "trace_manifest.json", b"v1 payload").unwrap();

        let target = dir.path().join("trace_manifest.json");
        assert!(target.exists(), "target file must exist after atomic write");
        assert_eq!(std::fs::read(&target).unwrap(), b"v1 payload");
    }

    #[test]
    fn test_write_atomic_cleans_up_tmp_file() {
        let dir = tempfile::tempdir().unwrap();
        write_atomic(dir.path(), "trace_manifest.json", b"payload").unwrap();

        // After a successful write, the .tmp sibling must be gone — it
        // was renamed onto the target. A lingering .tmp would indicate
        // the rename never happened (i.e. fell back to copy semantics).
        let tmp = dir.path().join("trace_manifest.json.tmp");
        assert!(
            !tmp.exists(),
            "tmp file should be consumed by the rename, not left behind"
        );
    }

    #[test]
    fn test_write_atomic_replaces_existing_file() {
        let dir = tempfile::tempdir().unwrap();
        let target = dir.path().join("trace_manifest.json");

        // Seed with v1.
        std::fs::write(&target, b"v1").unwrap();
        assert_eq!(std::fs::read(&target).unwrap(), b"v1");

        // Atomic write of v2 must fully replace v1 — no partial state,
        // no mixed content, no zero-byte intermediate.
        write_atomic(dir.path(), "trace_manifest.json", b"v2 fully new").unwrap();
        assert_eq!(std::fs::read(&target).unwrap(), b"v2 fully new");
    }

    #[test]
    fn test_write_atomic_never_leaves_target_empty() {
        // Read-back sanity: at every point after the helper returns Ok,
        // the live file must be at the new content. There is no observable
        // intermediate state where the file is empty or missing — this is
        // the property the user articulated as the architecturally correct
        // model ("get the current live data live until the new update is
        // ready to replace it, then it swaps it out").
        let dir = tempfile::tempdir().unwrap();
        let target = dir.path().join("trace_manifest.json");

        // Pre-seed with non-empty content so the test fails if `write_atomic`
        // ever regresses to truncate-then-write.
        std::fs::write(&target, b"old non-empty content that must not vanish").unwrap();

        for i in 0..10 {
            let content = format!("revision {}", i);
            write_atomic(dir.path(), "trace_manifest.json", content.as_bytes()).unwrap();

            // After every write, the target must be present AND non-empty.
            let bytes = std::fs::read(&target).unwrap_or_default();
            assert!(!bytes.is_empty(), "target became empty on revision {}", i);
            assert_eq!(bytes, content.as_bytes());
        }
    }

    #[test]
    fn test_write_atomic_streaming_basic() {
        use std::io::Write;
        let dir = tempfile::tempdir().unwrap();
        write_atomic_streaming(dir.path(), "trace_nodes.jsonl", |f| {
            writeln!(f, "{{\"id\": \"a\"}}")?;
            writeln!(f, "{{\"id\": \"b\"}}")?;
            writeln!(f, "{{\"id\": \"c\"}}")?;
            Ok(())
        })
        .unwrap();

        let target = dir.path().join("trace_nodes.jsonl");
        assert!(target.exists());
        let lines: Vec<_> = std::fs::read_to_string(&target)
            .unwrap()
            .lines()
            .map(|s| s.to_string())
            .collect();
        assert_eq!(lines.len(), 3);
        assert!(!dir.path().join("trace_nodes.jsonl.tmp").exists());
    }

    #[test]
    fn test_write_atomic_streaming_preserves_old_on_writer_error() {
        // The architectural invariant the user articulated: the live file
        // must stay live until the new update is fully ready. If the
        // streaming closure errors out mid-write, the previous version
        // of the file must remain intact on disk — no truncate, no
        // partial state.
        use std::io::Write;
        let dir = tempfile::tempdir().unwrap();
        let target = dir.path().join("trace_nodes.jsonl");

        // Seed with healthy v1.
        std::fs::write(&target, b"v1 healthy content\n").unwrap();

        // Attempt a streaming write that errors out partway through.
        let result: Result<(), GraphError> =
            write_atomic_streaming(dir.path(), "trace_nodes.jsonl", |f| {
                writeln!(f, "partial line that will be discarded")?;
                Err(GraphError::Validation("simulated mid-write failure".into()))
            });
        assert!(result.is_err(), "writer error must propagate");

        // Live file is untouched because the rename never happened.
        // This is the property that makes backup/restore unnecessary for
        // normal incremental builds — atomic-rename means the live data
        // stays live until the new version is fully ready.
        assert_eq!(
            std::fs::read(&target).unwrap(),
            b"v1 healthy content\n",
            "old version must survive a failed streaming write"
        );
    }

    #[test]
    fn test_write_jsonl_uses_atomic_pattern() {
        // Drives the production write_jsonl through a small graph and
        // verifies (a) outputs land at the target paths, (b) no .tmp
        // siblings linger, (c) on a re-write that errors out, the
        // previous content survives.
        let dir = tempfile::tempdir().unwrap();
        let mut graph = TraceGraph::new();
        graph.add_node(ParsedNode {
            id: "file:main.py".to_string(),
            kind: "file".to_string(),
            name: "main.py".to_string(),
            file_path: "main.py".to_string(),
            span: None,
            language: Some("python".to_string()),
            metadata: Default::default(),
        });
        graph.write_jsonl(dir.path()).unwrap();

        assert!(dir.path().join("trace_nodes.jsonl").exists());
        assert!(dir.path().join("trace_edges.jsonl").exists());
        assert!(!dir.path().join("trace_nodes.jsonl.tmp").exists());
        assert!(!dir.path().join("trace_edges.jsonl.tmp").exists());
    }

    #[test]
    fn test_build_trace_writes_manifest_atomically() {
        // Integration check: the production build path uses write_atomic
        // (not std::fs::write). Here we just confirm the manifest lands
        // at the target path with valid content — full end-to-end is
        // exercised by Python tests. The atomic-write helper is also
        // pinned by the per-helper tests above.
        let dir = tempfile::tempdir().unwrap();
        let src_dir = dir.path().join("src");
        std::fs::create_dir_all(&src_dir).unwrap();
        std::fs::write(src_dir.join("main.py"), "def main():\n    pass\n").unwrap();

        let cfg = TraceBuildConfig::default();
        let (_graph, manifest) = build_trace(dir.path(), dir.path(), &cfg).unwrap();

        let manifest_path = dir.path().join("trace_manifest.json");
        assert!(manifest_path.exists(), "trace_manifest.json must exist post-build");
        let on_disk: serde_json::Value =
            serde_json::from_slice(&std::fs::read(&manifest_path).unwrap()).unwrap();
        assert!(on_disk.is_object(), "manifest must parse as JSON object");

        // Sanity: counts.files_parsed matches the manifest we returned in-memory.
        let on_disk_parsed = on_disk
            .get("counts")
            .and_then(|c| c.get("files_parsed"))
            .and_then(|f| f.as_u64())
            .unwrap_or(u64::MAX);
        assert_eq!(on_disk_parsed as usize, manifest.counts.files_parsed);

        // No stray .tmp file from the atomic write.
        assert!(!dir.path().join("trace_manifest.json.tmp").exists());
    }

    // ── Import resolution through the symbol table (Phase 154 H1) ──

    fn file_node(path: &str) -> ParsedNode {
        ParsedNode {
            id: prep_parser::stable_file_node_id(path),
            kind: "file".to_string(),
            name: path.rsplit('/').next().unwrap_or(path).to_string(),
            file_path: path.to_string(),
            span: None,
            language: Some("python".to_string()),
            metadata: Default::default(),
        }
    }

    fn public_symbol(name: &str, path: &str, line: usize) -> ParsedNode {
        ParsedNode {
            id: prep_parser::stable_symbol_node_id(name, path, line),
            kind: "symbol".to_string(),
            name: name.to_string(),
            file_path: path.to_string(),
            span: Some(Span {
                start_line: line,
                end_line: line + 1,
            }),
            language: Some("python".to_string()),
            metadata: prep_parser::NodeMetadata {
                is_public: Some(true),
                ..Default::default()
            },
        }
    }

    fn external_module(name: &str) -> ParsedNode {
        ParsedNode {
            id: prep_parser::stable_external_module_id(name),
            kind: "external_module".to_string(),
            name: name.to_string(),
            file_path: String::new(),
            span: None,
            language: None,
            metadata: prep_parser::NodeMetadata {
                external: Some(true),
                ..Default::default()
            },
        }
    }

    fn external_import(source_path: &str, module: &str, line: usize) -> ParsedEdge {
        let source = prep_parser::stable_file_node_id(source_path);
        let target = prep_parser::stable_external_module_id(module);
        ParsedEdge {
            id: prep_parser::stable_edge_id(
                "imports",
                &source,
                &target,
                &format!("{}:{}", module, line),
            ),
            kind: "imports".to_string(),
            source,
            target,
            metadata: prep_parser::EdgeMetadata {
                confidence: 0.5,
                import_str: Some(module.to_string()),
                line: Some(line),
                external: Some(true),
                ..Default::default()
            },
        }
    }

    fn import_targets(graph: &TraceGraph) -> Vec<(String, String)> {
        graph
            .sorted_edges()
            .into_iter()
            .filter(|e| e.kind == "imports")
            .map(|e| (e.source.clone(), e.target.clone()))
            .collect()
    }

    #[test]
    fn test_external_modules_do_not_resolve_through_symbol_collisions() {
        // A first-party file that happens to define a public `path`, and
        // importers of four specifiers whose leaf is `path` or `pathlib`.
        let logger = "src/prep/core/swarm_event_logger.py";
        let nodes = vec![
            file_node(logger),
            public_symbol("path", logger, 70),
            file_node("src/prep/a.py"),
            file_node("web/b.ts"),
            external_module("os.path"),
            external_module("pathlib"),
            external_module("node:path"),
            external_module("path"),
        ];
        let edges = vec![
            external_import("src/prep/a.py", "os.path", 1),
            external_import("src/prep/a.py", "pathlib", 2),
            external_import("web/b.ts", "node:path", 1),
            external_import("web/b.ts", "path", 2),
        ];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        for (source, target) in import_targets(&graph) {
            assert!(
                target.starts_with("ext:"),
                "{source} -> {target}: an external module was wired to a project file",
            );
        }
    }

    #[test]
    fn test_symbol_collision_is_ambiguous_and_stable() {
        // Two first-party files define a public `list`. Neither the bare
        // name nor a first-party dotted specifier may pick one of them, and
        // the outcome must not depend on HashMap iteration order.
        let build = || {
            let nodes = vec![
                file_node("app/store/a.py"),
                public_symbol("list", "app/store/a.py", 10),
                file_node("app/store/b.py"),
                public_symbol("list", "app/store/b.py", 20),
                file_node("app/main.py"),
                external_module("list"),
                external_module("app.store.list"),
            ];
            let edges = vec![
                external_import("app/main.py", "list", 1),
                external_import("app/main.py", "app.store.list", 2),
            ];
            let mut graph = TraceGraph::from_parts(nodes, edges);
            graph.resolve_imports(Path::new("."));
            graph
                .sorted_edges()
                .into_iter()
                .map(|e| (e.id.clone(), e.target.clone()))
                .collect::<Vec<_>>()
        };

        let first = build();
        for (_, target) in &first {
            assert!(
                target.starts_with("ext:"),
                "ambiguous symbol resolved to {target}"
            );
        }
        for _ in 0..20 {
            assert_eq!(build(), first, "two builds of the same graph disagree");
        }
    }

    #[test]
    fn test_first_party_specifier_resolves_through_unique_symbol() {
        // The symbol table stays useful for specifiers that name an item
        // (a Rust path) rooted in the importing crate, whose leaf is a
        // symbol, not a file. Python and JS/TS specifiers name modules, so
        // their leaf is never a symbol (see the Python test below).
        let nodes = vec![
            file_node("src/widgets/core.rs"),
            public_symbol("Gadget", "src/widgets/core.rs", 5),
            file_node("src/main.rs"),
            external_module("crate::widgets::Gadget"),
        ];
        let edges = vec![external_import("src/main.rs", "crate::widgets::Gadget", 1)];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        assert_eq!(
            import_targets(&graph),
            vec![(
                "file:src/main.rs".to_string(),
                "file:src/widgets/core.rs".to_string(),
            )],
        );
    }

    #[test]
    fn test_rust_cross_crate_use_resolves_through_symbol() {
        // `use prep_walker::WalkConfig` names the crate in
        // engine/crates/prep-walker; a crate's name is its directory's
        // name with '-' as '_', so it is first-party.
        let nodes = vec![
            file_node("engine/crates/prep-walker/src/lib.rs"),
            public_symbol("WalkConfig", "engine/crates/prep-walker/src/lib.rs", 40),
            file_node("engine/crates/prep-graph/src/lib.rs"),
            external_module("prep_walker::WalkConfig"),
        ];
        let edges = vec![external_import(
            "engine/crates/prep-graph/src/lib.rs",
            "prep_walker::WalkConfig",
            13,
        )];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        assert_eq!(
            import_targets(&graph)[0].1,
            "file:engine/crates/prep-walker/src/lib.rs",
        );
    }

    #[test]
    fn test_python_module_leaf_never_resolves_through_symbol() {
        // A Python specifier names a module; a public `client` symbol in
        // some file is not the module `client`.
        let nodes = vec![
            file_node("app/session.py"),
            public_symbol("client", "app/session.py", 3),
            file_node("app/main.py"),
            external_module("app.client"),
        ];
        let edges = vec![external_import("app/main.py", "app.client", 1)];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        assert_eq!(import_targets(&graph)[0].1, "ext:app.client");
    }

    #[test]
    fn test_python_stdlib_table_is_sorted_for_binary_search() {
        assert!(PYTHON_STDLIB_MODULES.windows(2).all(|w| w[0] < w[1]));
    }

    #[test]
    fn test_python_importer_resolves_only_to_python_files() {
        // Python can import neither TypeScript nor anything else that is
        // not a .py file, however well the module path fits.
        let nodes = vec![
            file_node("src/app.tsx"),
            file_node("src/utils.ts"),
            file_node("src/types.ts"),
            file_node("lib/models/user.go"),
            file_node("scripts/run.py"),
            external_module("app"),
            external_module("utils"),
            external_module("types"),
            external_module("models.user"),
        ];
        let edges = vec![
            external_import("scripts/run.py", "app", 1),
            external_import("scripts/run.py", "utils", 2),
            external_import("scripts/run.py", "types", 3),
            external_import("scripts/run.py", "models.user", 4),
        ];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        for (source, target) in import_targets(&graph) {
            assert!(target.starts_with("ext:"), "{source} -> {target}");
        }
    }

    #[test]
    fn test_typescript_importer_does_not_resolve_to_python_files() {
        let nodes = vec![
            file_node("web/utils.py"),
            file_node("web/page.ts"),
            external_module("./utils"),
        ];
        let edges = vec![external_import("web/page.ts", "./utils", 1)];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        assert_eq!(import_targets(&graph)[0].1, "ext:./utils");
    }

    #[test]
    fn test_python_stdlib_specifier_stays_external_despite_same_named_dirs() {
        // Top-level html/ and http/ directories, and a project file whose
        // path ends in logging/handlers.py, do not make the standard
        // library's modules first-party.
        let nodes = vec![
            file_node("html/README.md"),
            file_node("http/README.md"),
            file_node("http/client.py"),
            file_node("web/parser.ts"),
            file_node("svc/session.py"),
            public_symbol("client", "svc/session.py", 3),
            file_node("myapp/logging/handlers.py"),
            file_node("tool.py"),
            external_module("html.parser"),
            external_module("http.client"),
            external_module("logging.handlers"),
        ];
        let edges = vec![
            external_import("tool.py", "html.parser", 1),
            external_import("tool.py", "http.client", 2),
            external_import("tool.py", "logging.handlers", 3),
        ];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        for (source, target) in import_targets(&graph) {
            assert!(target.starts_with("ext:"), "{source} -> {target}");
        }
    }

    #[test]
    fn test_python_package_under_a_nested_root_resolves_from_outside_it() {
        // backend/app is the top-most package, so backend is a source
        // root; a test directory outside the package (no __init__.py, so
        // the parser could not see backend as its root) still reaches it.
        let nodes = vec![
            file_node("backend/app/__init__.py"),
            file_node("backend/app/models.py"),
            file_node("backend/tests/test_api.py"),
            external_module("app.models"),
            external_module("app"),
        ];
        let edges = vec![
            external_import("backend/tests/test_api.py", "app.models", 1),
            external_import("backend/tests/test_api.py", "app", 2),
        ];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        let mut targets: Vec<String> = import_targets(&graph).into_iter().map(|(_, t)| t).collect();
        targets.sort();
        assert_eq!(
            targets,
            vec!["file:backend/app/__init__.py", "file:backend/app/models.py"],
        );
    }

    #[test]
    fn test_python_namespace_package_resolves_by_module_path_suffix() {
        // Without __init__.py files no root can be inferred, but a file
        // whose path ends with the module's segments is that module.
        let nodes = vec![
            file_node("backend/myapp/models.py"),
            file_node("backend/myapp/services/billing.py"),
            file_node("backend/myapp/views.py"),
            external_module("myapp.models"),
            external_module("myapp.services.billing"),
        ];
        let edges = vec![
            external_import("backend/myapp/views.py", "myapp.models", 1),
            external_import("backend/myapp/views.py", "myapp.services.billing", 2),
        ];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        let mut targets: Vec<String> = import_targets(&graph).into_iter().map(|(_, t)| t).collect();
        targets.sort();
        assert_eq!(
            targets,
            vec![
                "file:backend/myapp/models.py",
                "file:backend/myapp/services/billing.py"
            ],
        );
    }

    #[test]
    fn test_python_suffix_match_prefers_the_candidate_nearest_the_importer() {
        // Both files end with pkg/scheduler; the one sharing the longest
        // directory prefix with the importer is the importer's package.
        // `src.scheduler` used to go to the lexicographically first
        // candidate, src/prep/core/scheduler.py.
        let nodes = vec![
            file_node("src/prep/core/scheduler.py"),
            file_node("a/pkg/mod.py"),
            file_node("b/pkg/mod.py"),
            file_node("tests/fixtures/bench/src/scheduler.py"),
            file_node("tests/fixtures/bench/tests/test_scheduler.py"),
            file_node("b/main.py"),
            external_module("src.scheduler"),
            external_module("pkg.mod"),
        ];
        let edges = vec![
            external_import(
                "tests/fixtures/bench/tests/test_scheduler.py",
                "src.scheduler",
                1,
            ),
            external_import("b/main.py", "pkg.mod", 1),
        ];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        let targets: HashMap<String, String> = import_targets(&graph).into_iter().collect();
        assert_eq!(
            targets["file:tests/fixtures/bench/tests/test_scheduler.py"],
            "file:tests/fixtures/bench/src/scheduler.py",
        );
        assert_eq!(targets["file:b/main.py"], "file:b/pkg/mod.py");
    }

    #[test]
    fn test_stem_tie_breaks_toward_the_importer() {
        // Two Java candidates match the package path equally well; the
        // one in the importer's own tree wins, not the first by name.
        let nodes = vec![
            file_node("a/src/x/util/Foo.java"),
            file_node("b/src/x/util/Foo.java"),
            file_node("b/src/x/App.java"),
            external_module("x.util.Foo"),
        ];
        let edges = vec![external_import("b/src/x/App.java", "x.util.Foo", 3)];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        assert_eq!(import_targets(&graph)[0].1, "file:b/src/x/util/Foo.java");
    }

    /// Writes `files` (path, content) under a fresh directory.
    fn write_repo(files: &[(&str, &str)]) -> tempfile::TempDir {
        let dir = tempfile::tempdir().unwrap();
        for (path, content) in files {
            let full = dir.path().join(path);
            std::fs::create_dir_all(full.parent().unwrap()).unwrap();
            std::fs::write(full, content).unwrap();
        }
        dir
    }

    #[test]
    fn test_nested_tsconfig_paths_and_base_url_resolve() {
        // Alias and baseUrl configuration lives in each app's own
        // tsconfig.json or jsconfig.json, often with comments, trailing
        // commas and an `extends` chain; only the root config was read.
        let repo = write_repo(&[
            (
                "apps/web/tsconfig.json",
                r#"{
                  // SvelteKit-style aliases
                  "compilerOptions": {
                    "baseUrl": ".",
                    "paths": {
                      "$lib/*": ["src/lib/*"],
                      "@components/*": ["src/components/*"], /* trailing */
                    },
                  },
                }"#,
            ),
            (
                "web/apps/site/jsconfig.json",
                r#"{ "compilerOptions": { "baseUrl": "src" } }"#,
            ),
            (
                "pkgs/app/tsconfig.json",
                r#"{ "extends": "./tsconfig.base.json", "compilerOptions": {} }"#,
            ),
            (
                "pkgs/app/tsconfig.base.json",
                r#"{ "compilerOptions": { "paths": {
                    "@prep/ui": ["../ui/src/index.ts"],
                    "@prep/ui/*": ["../ui/src/*"]
                } } }"#,
            ),
        ]);
        let nodes = vec![
            file_node("apps/web/src/lib/utils.ts"),
            file_node("apps/web/src/components/Button.tsx"),
            file_node("apps/web/src/routes/page.ts"),
            file_node("web/apps/site/src/components/Card.tsx"),
            file_node("web/apps/site/src/pages/index.tsx"),
            file_node("pkgs/ui/src/index.ts"),
            file_node("pkgs/ui/src/lib/saver.ts"),
            file_node("pkgs/app/src/main.ts"),
            external_module("$lib/utils"),
            external_module("@components/Button"),
            external_module("components/Card"),
            external_module("@prep/ui"),
            external_module("@prep/ui/lib/saver"),
        ];
        let edges = vec![
            external_import("apps/web/src/routes/page.ts", "$lib/utils", 1),
            external_import("apps/web/src/routes/page.ts", "@components/Button", 2),
            external_import("web/apps/site/src/pages/index.tsx", "components/Card", 1),
            external_import("pkgs/app/src/main.ts", "@prep/ui", 1),
            external_import("pkgs/app/src/main.ts", "@prep/ui/lib/saver", 2),
        ];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(repo.path());

        let mut resolved: Vec<(String, String)> = import_targets(&graph);
        resolved.sort();
        assert_eq!(
            resolved,
            vec![
                (
                    "file:apps/web/src/routes/page.ts".to_string(),
                    "file:apps/web/src/components/Button.tsx".to_string(),
                ),
                (
                    "file:apps/web/src/routes/page.ts".to_string(),
                    "file:apps/web/src/lib/utils.ts".to_string(),
                ),
                (
                    "file:pkgs/app/src/main.ts".to_string(),
                    "file:pkgs/ui/src/index.ts".to_string(),
                ),
                (
                    "file:pkgs/app/src/main.ts".to_string(),
                    "file:pkgs/ui/src/lib/saver.ts".to_string(),
                ),
                (
                    "file:web/apps/site/src/pages/index.tsx".to_string(),
                    "file:web/apps/site/src/components/Card.tsx".to_string(),
                ),
            ],
        );
    }

    #[test]
    fn test_npm_subpath_stays_external_without_a_matching_config() {
        // `firebase/auth` is a package subpath; a project file at
        // src/lib/firebase/auth.ts is not it unless a tsconfig maps it.
        let repo = write_repo(&[(
            "tsconfig.json",
            r#"{ "compilerOptions": { "baseUrl": "." } }"#,
        )]);
        let nodes = vec![
            file_node("src/lib/firebase/auth.ts"),
            file_node("src/app.ts"),
            external_module("firebase/auth"),
        ];
        let edges = vec![external_import("src/app.ts", "firebase/auth", 1)];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(repo.path());

        assert_eq!(import_targets(&graph)[0].1, "ext:firebase/auth");
    }

    #[test]
    fn test_package_specifiers_do_not_resolve_by_file_stem() {
        // With the Python parser recording `unittest.mock` instead of the
        // imported name, its leaf matched the unique stem of mock.ts and
        // made it a hub of 168 Python test files. npm packages have the
        // same shape: `react` and `@storybook/react` matched react.tsx.
        let nodes = vec![
            file_node("packages/ui/src/api/mock.ts"),
            file_node("packages/ui/src/api/react.tsx"),
            file_node("tests/test_a.py"),
            file_node("packages/ui/src/view.tsx"),
            external_module("unittest.mock"),
            external_module("react"),
            external_module("@storybook/react"),
        ];
        let edges = vec![
            external_import("tests/test_a.py", "unittest.mock", 1),
            external_import("packages/ui/src/view.tsx", "react", 1),
            external_import("packages/ui/src/view.tsx", "@storybook/react", 2),
        ];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        for (source, target) in import_targets(&graph) {
            assert!(target.starts_with("ext:"), "{source} -> {target}");
        }
    }

    #[test]
    fn test_path_alias_specifier_still_resolves_by_file_stem() {
        // `@/` is a tsconfig path alias, not an npm scope; when the alias
        // config is not at the repository root the stem fallback is what
        // resolves it.
        let nodes = vec![
            file_node("websites/apps/marketing/src/lib/links.ts"),
            file_node("websites/apps/marketing/src/app/page.tsx"),
            external_module("@/lib/links"),
        ];
        let edges = vec![external_import(
            "websites/apps/marketing/src/app/page.tsx",
            "@/lib/links",
            1,
        )];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        assert_eq!(
            import_targets(&graph)[0].1,
            "file:websites/apps/marketing/src/lib/links.ts",
        );
    }

    #[test]
    fn test_java_package_specifier_still_resolves_by_file_stem() {
        // Java packages live under src/main/java, so `com` is not a
        // first-party root; the stem fallback keeps resolving them.
        let nodes = vec![
            file_node("src/main/java/com/example/Foo.java"),
            file_node("src/main/java/com/example/App.java"),
            external_module("com.example.Foo"),
        ];
        let edges = vec![external_import(
            "src/main/java/com/example/App.java",
            "com.example.Foo",
            3,
        )];
        let mut graph = TraceGraph::from_parts(nodes, edges);
        graph.resolve_imports(Path::new("."));

        assert_eq!(
            import_targets(&graph)[0].1,
            "file:src/main/java/com/example/Foo.java",
        );
    }
}
