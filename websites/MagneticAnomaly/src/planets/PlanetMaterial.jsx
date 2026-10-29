/* eslint-disable react-hooks/immutability */
import React, { useRef, useMemo, useEffect, useLayoutEffect, useCallback } from 'react';
import { useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { useGeneratedNormalMap } from './normalMapGenerator';

/**
 * PlanetMaterial: Lightweight planetary PBR material for WebGL.
 *
 * Key features:
 * 1. Supports true normal maps (pre-baked or generated on-the-fly from the diffuse map via Sobel convolution)
 *    as well as hardware screen-space bump perturbation.
 * 2. Dynamic perceptual roughness modulation: craters/regolith are rough and matte, while ridges/ice
 *    catch directional glints, eliminating the artificial "glossy billiard ball" reflection.
 * 3. Sun-aligned atmospheric Rayleigh / Fresnel limb scattering for gas giants (Saturn) and icy moons (Enceladus).
 * 4. High anisotropic filtering for sharp oblique texture sampling at planet horizons.
 */
export function PlanetMaterial({
  map,
  normalMap: propNormalMap = null,
  normalScale = 1.0,
  generateNormalMap = false,
  normalStrength = 3.5,
  bumpMap = null,
  bumpScale = 0.05,
  roughness = 0.85,
  metalness = 0.0,
  color = '#FFFFFF',
  roughnessModulation = 0.3,
  atmosphereColor = null,
  atmospherePower = 3.5,
  atmosphereIntensity = 0.0,
  sunDirection = [10, 10, 40],
  ...props
}) {
  const materialRef = useRef();
  const { gl } = useThree();

  // If generateNormalMap is requested and no explicit normalMap provided, generate it in ~20ms on the fly
  const autoNormalMap = useGeneratedNormalMap(
    generateNormalMap && !propNormalMap ? map : null,
    { strength: normalStrength }
  );

  const activeNormalMap = propNormalMap || autoNormalMap;

  const parsedNormalScale = useMemo(() => {
    if (activeNormalMap) {
      if (typeof normalScale === 'number') {
        return new THREE.Vector2(normalScale, normalScale);
      }
      if (Array.isArray(normalScale)) {
        return new THREE.Vector2(normalScale[0], normalScale[1]);
      }
      return normalScale;
    }
    return undefined;
  }, [activeNormalMap, normalScale]);

  // Parse color objects once
  const parsedAtmoColor = useMemo(() => {
    if (!atmosphereColor) return new THREE.Color(0, 0, 0);
    return atmosphereColor instanceof THREE.Color
      ? atmosphereColor
      : new THREE.Color(atmosphereColor);
  }, [atmosphereColor]);

  const sunDirNorm = useMemo(() => {
    const v = new THREE.Vector3(sunDirection[0], sunDirection[1], sunDirection[2]);
    return v.normalize();
  }, [sunDirection]);

  // Optimize texture parameters: anisotropic filtering for crisp horizon sampling.
  // Defaults for loaded textures are already mipmap-linear with mipmaps on, so
  // only an anisotropy change actually requires a GPU re-upload — and the map
  // is shared by several materials, so flag needsUpdate only when it changed.
  useEffect(() => {
    if (gl) {
      const maxAnisotropy = gl.capabilities?.getMaxAnisotropy?.() || 4;
      const target = Math.min(8, maxAnisotropy);
      if (map && map.anisotropy !== target) {
        map.anisotropy = target;
        map.needsUpdate = true;
      }
      if (activeNormalMap && activeNormalMap.anisotropy !== target) {
        activeNormalMap.anisotropy = target;
        activeNormalMap.needsUpdate = true;
      }
    }
  }, [map, activeNormalMap, gl]);

  // Compile-time shader injection
  const onBeforeCompile = useCallback(
    (shader) => {
      // Add custom uniforms
      shader.uniforms.uAtmosphereColor = { value: parsedAtmoColor };
      shader.uniforms.uAtmospherePower = { value: atmospherePower };
      shader.uniforms.uAtmosphereIntensity = {
        value: atmosphereColor ? atmosphereIntensity : 0.0,
      };
      shader.uniforms.uRoughnessModulation = { value: roughnessModulation };
      shader.uniforms.uSunDirection = { value: sunDirNorm };

      // Store reference on material for dynamic uniform updates if needed
      if (materialRef.current) {
        materialRef.current.userData.shader = shader;
      }

      // 1. Declarations injection in <common>
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <common>',
        `#include <common>
uniform vec3 uAtmosphereColor;
uniform float uAtmospherePower;
uniform float uAtmosphereIntensity;
uniform float uRoughnessModulation;
uniform vec3 uSunDirection;`
      );

      // 2. Dynamic roughness modulation in <roughnessmap_fragment>
      // Eliminates the unnatural uniform specular highlight of a smooth sphere
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>
#ifdef USE_MAP
  // Perceptual luminance of the diffuse texture
  float texLum = dot( diffuseColor.rgb, vec3( 0.299, 0.587, 0.114 ) );
  // Crater interiors and dark basalt regolith become rougher (diffuse matte),
  // while bright mineral ridges, ejecta, and frost have lower roughness for tactile glints
  roughnessFactor = clamp( roughnessFactor + ( 0.5 - texLum ) * uRoughnessModulation, 0.1, 1.0 );
#endif`
      );

      // 3. Atmospheric limb scattering & terminator relief in <opaque_fragment>
      // Uses sun direction in view space via Three.js built-in viewMatrix
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <opaque_fragment>',
        `
if ( uAtmosphereIntensity > 0.0 ) {
  // Atmosphere is a limb phenomenon: compute it from the UNPERTURBED
  // surface normal. geometryNormal carries the normal-map/bump noise, so
  // sampling it made the rim glow flicker at texel scale as the planet
  // rotated — and the glow sits at the Bloom threshold, which amplified
  // the noise into whole-canvas pulsing (reported as light-bulb
  // flickering; isolated via the ?nogl=atmosphere kill switch).
  vec3 viewDir = normalize( vViewPosition );
  // saturate, not max(0, ...): where the disc faces the camera head-on the
  // dot of two unit vectors rounds to 1.0000001, and pow() of the negative
  // base is NaN. Bloom's mipmap blur smears one NaN pixel into a full-frame
  // black flash, so a single bad texel blanks the whole canvas.
  float NdotV = saturate( dot( nonPerturbedNormal, viewDir ) );
  float fresnel = pow( 1.0 - NdotV, uAtmospherePower );

  // Transform world sun direction into view space
  vec3 sunDirView = normalize( mat3( viewMatrix ) * uSunDirection );
  // No night-side floor: the limb only glows where the sun actually grazes it,
  // otherwise the dark side picks up a faint halo that reads as ambient light
  float sunFactor = pow( saturate( dot( nonPerturbedNormal, sunDirView ) ), 1.5 );

  outgoingLight += uAtmosphereColor * ( fresnel * uAtmosphereIntensity * sunFactor );
}
#include <opaque_fragment>`
      );
    },
    [
      parsedAtmoColor,
      atmospherePower,
      atmosphereIntensity,
      roughnessModulation,
      sunDirNorm,
      atmosphereColor,
    ]
  );

  // Keep uniforms updated if props change without recompiling
  useEffect(() => {
    if (materialRef.current?.userData?.shader) {
      const uniforms = materialRef.current.userData.shader.uniforms;
      if (uniforms.uAtmosphereColor) uniforms.uAtmosphereColor.value.copy(parsedAtmoColor);
      if (uniforms.uAtmospherePower) uniforms.uAtmospherePower.value = atmospherePower;
      if (uniforms.uAtmosphereIntensity)
        uniforms.uAtmosphereIntensity.value = atmosphereColor ? atmosphereIntensity : 0.0;
      if (uniforms.uRoughnessModulation)
        uniforms.uRoughnessModulation.value = roughnessModulation;
      if (uniforms.uSunDirection) uniforms.uSunDirection.value.copy(sunDirNorm);
    }
  }, [
    parsedAtmoColor,
    atmospherePower,
    atmosphereIntensity,
    roughnessModulation,
    sunDirNorm,
    atmosphereColor,
  ]);

  // All planets share one shader program: the injected GLSL is identical for
  // every instance and all variation is uniform-driven (uAtmosphereIntensity 0
  // disables the glow), so a constant cache key keeps the program count at one.
  useLayoutEffect(() => {
    if (materialRef.current) {
      materialRef.current.customProgramCacheKey = () => 'PlanetMaterial';
    }
  }, []);

  return (
    <meshStandardMaterial
      ref={materialRef}
      map={map}
      normalMap={activeNormalMap || undefined}
      normalScale={parsedNormalScale}
      bumpMap={!activeNormalMap ? (bumpMap || map) : undefined}
      bumpScale={!activeNormalMap ? bumpScale : undefined}
      roughness={roughness}
      metalness={metalness}
      color={color}
      onBeforeCompile={onBeforeCompile}
      {...props}
    />
  );
}

export default PlanetMaterial;
