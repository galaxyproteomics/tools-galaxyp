# Thyra

Thyra converts imaging mass spectrometry (MSI) data into the open
[SpatialData](https://spatialdata.scverse.org/) format: the spectrum of every
pixel, the ion mobility and the MS/MS, together with the TIC image, the optical
image when the acquisition has one, and a validated description of the
acquisition.

The Galaxy wrapper accepts imzML input (continuous and processed mode, with or
without an ion mobility array). Bruker, Waters and PHI data must first be
exported as imzML from the vendor software. The output is a
`spatialdata.zip` dataset that the Galaxy [SpatialData
suite](https://github.com/galaxyproject/tools-iuc/tree/main/tools/spatialdata),
Squidpy tools read directly.

## Links

- Thyra documentation: <https://m4i-imaging-mass-spectrometry.github.io/thyra/>
- Thyra repository: <https://github.com/M4i-Imaging-Mass-Spectrometry/thyra>
- Issue requesting the wrapper: <https://github.com/galaxyproteomics/tools-galaxyp/issues/863>

## Test data

`synthetic_brain.imzml` / `synthetic_brain.ibd` were generated with thyra's own
`thyra-example-data` command (`thyra-example-data synthetic_brain.imzML`),
which writes a small synthetic imzML dataset; the store used for the expected
output assertions was converted with the tool's defaults.
