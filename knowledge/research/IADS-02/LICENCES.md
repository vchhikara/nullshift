# Licences and provenance

This package is an original research blueprint and reference implementation generated for the requested private independent reproduction. No third-party paper, closed source, vendor binaries, copyrighted documentation text or restricted material is redistributed. Sources are linked in the source registry and paraphrased in the analysis; their respective rights remain with their authors. Non-commercial intent is not authorization to access or redistribute proprietary materials. Public availability is not a blanket license. Consult upstream licenses and vendor agreements for actual usage.

Original reference code under `13-Reference-Implementations/nullshift` and `tests` is offered under the MIT terms below for reproduction, to the extent rights in the generated code exist. This is a suggested permissive licensing choice for newly generated reference code only, not a license grant over any user's other work or external material. No publication action was taken. The blueprint and experiment evidence are provided to the requester for private research; no vendor endorsement or warranty.

## MIT terms for original reference code

Copyright (c) 2026 NullShift reference implementation contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## External dependencies and references

- Python: PSF license; SQLite: public domain dedication; NumPy and scikit-learn: BSD-family (BSD-3-Clause); dependencies installed in environment, not redistributed. Consult package metadata and upstream license files, including bundled native libraries and transitive dependencies (SciPy, joblib, threadpoolctl). Direct version pins are not an SBOM or a complete license audit.
- Twitter AnomalyDetection: GPLv3 per S25, link only, no code copied; if using or redistributing it, comply with its terms.
- River: BSD-3-Clause (verify exact release); MLflow/Flink and TFX: Apache-2.0 (verify exact release); all optional link-only references. PostgreSQL license, DuckDB MIT (verify release). Other candidates are described in technology selection; not bundled.
- Academic references use citation, no PDF distribution or copying; open-access status does not imply all supplemental code/data can be redistributed.

Before building a distributable product, generate a resolved SBOM and license/notice inventory, confirm model/data licenses, container/base image licenses, IGA SDK and API contract terms, export obligations and applicable privacy law. No legal opinion or commercial clearance asserted.
