# FUSION-AI — Siri-Inspired AI Voice Core Technical Notes

## 1. Mathematical & Graphical Formulation

### A. Non-Uniform Organic Perimeter Deformation
To prevent the core from appearing as a static circle or standard 3D sphere, the perimeter uses polar-coordinate 3D Simplex procedural noise combined with multi-harmonic radial deformation:

$$r(\theta, \phi, t) = R_0 \cdot \left(1.0 + \sum_{i=1}^3 A_i \cdot \sin(k_i \cdot \theta + \omega_i \cdot t + \phi_i) \cdot (0.2 + 1.8 \cdot \text{audioFFT})\right)$$

Where:
- $R_0 = 1.35$ (Equilibrium Radius)
- $A_i \in [0.04, 0.08]$ (Harmonic Amplitude)
- $k_i \in [2.0, 5.0]$ (Harmonic Frequency around perimeter)
- $\text{audioFFT}$ is the normalized frequency/energy band extracted via the Web Audio API AnalyserNode.

### B. Fluid Caustics & Dark Void Interior
The fragment shader computes view-dependent Fresnel rim lighting and internal volumetric caustics:

$$\text{Fresnel} = \left(1.0 - \max(\vec{N} \cdot \vec{V}, 0.0)\right)^{3.2}$$

- **Core Void**: For $\vec{N} \cdot \vec{V} \to 1.0$ (view normal facing camera), color drops to pitch dark midnight navy/black (`vec3(0.003, 0.006, 0.018)`).
- **Caustic Ribbon Waves**: Flowing Fractional Brownian Motion (fBm) in polar coordinates generates fluid turbulence in Electric Cyan (`#00E5FF`), Turquoise (`#20E6D0`), and Deep Royal Blue (`#1677FF`).
- **Specular Refraction**: Controlled Blinn-Phong highlight glint with high power factor ($p = 42.0$) simulating smooth curved glass caustics.

### C. Web Audio API Coupling
The `FusionAudioVisualizer` extracts:
1. **Bass Energy (20Hz - 250Hz)**: Drives radial expansion of the core boundary.
2. **Midrange Energy (250Hz - 2000Hz)**: Modulates internal caustic fluid flow velocity and center sine waveform undulation.
3. **Treble Energy (2000Hz - 16000Hz)**: Drives high-frequency ripple harmonics across the perimeter edge ribbons.
4. **TTS Playback Integration**: When speech synthesis is active, the HTMLAudioElement is routed through a `MediaElementAudioSourceNode` directly into the `AnalyserNode`.

### D. Interaction States
1. `idle`: $\omega = 0.8\text{ rad/s}$, subtle breathing pulse.
2. `connecting`: Radial scanning wave with phase sweep.
3. `listening`: Boundary deformation amplitude boosted $2.5\times$ reacting to live mic input.
4. `thinking`: High-velocity internal swirling caustics with electric blue core illumination.
5. `speaking`: Multi-harmonic undulation driven by assistant TTS frequency spectrum.
6. `error`: Restrained ruby-amber pulse without aggressive visual flashing.
7. `disabled`: Reduced-motion static glass silhouette.

