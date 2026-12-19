# Third-party notices

## CUAD — Contracts Understanding Atticus Dataset

ClauseLab uses the public **CUAD v1** dataset solely for research and evaluation.
The dataset and its annotations are the work of The Atticus Project, Inc. and
its contributors, and are distributed under the **Creative Commons Attribution
4.0 International (CC BY 4.0)** license.

- Dataset page: <https://www.atticusprojectai.org/cuad>
- License evidence (official legal page): <https://www.atticusprojectai.org/legal/>
- License: <https://creativecommons.org/licenses/by/4.0/>
- Official repository: <https://github.com/The-Atticus-Project/cuad>
- Paper: Dan Hendrycks, Collin Burns, Anya Chen and Spencer Ball, *CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review*, NeurIPS 2021, <https://arxiv.org/abs/2103.06268>.

Attribution: © The Atticus Project, Inc. — CUAD v1, licensed CC BY 4.0.

ClauseLab's MIT license applies only to ClauseLab code and its own
documentation. It does **not** relicense CUAD data, annotations, or quoted
excerpts. Any redistribution or adaptation of CUAD data must credit The Atticus
Project, link to CC BY 4.0, and indicate changes.

The raw CUAD download is not committed to this repository. The downloader
records its source, retrieval date and checksums in
`data/manifests/cuad_provenance.json`; a few short attributed excerpts under
`data/samples/` are included for the local review demo.

CUAD was published in 2021 and may be present in the training data of later
models. Results in this repository describe only the selected CUAD subset and
split; they are not evidence of universal accuracy or legal correctness.
