## Catalog of Manuscripts of Venice (Մայր ցուցակ հայերէն ձեռագրաց մատենադարանին Մխիթարեանց ի Վենետիկ)

* 📌 **The catalog**: https://catalog.mechitar.org

* 📰 **Blog post**: https://calfa.fr/blog/47

This repository contains raw bibliographic records of the catalog of Armenian manuscripts from San Lazzaro Island in Venice (Mekhitarist), published in 8 volumes between 1914 and 1998 by the Mekhitarist Fathers.

The catalog has been digitized by OCR in collaboration with Calfa in order to offer a fully searchable digital version. The online catalog offers a search by keywords as well as by type of writing, place of copy or even named entities. PDF volumes can be found on the site of the [Fundamental Scientific Library of NASRA](http://serials.flib.sci.am/matenagitutyun/test/index.html).

### Methodology and results

The catalog has been extracted with [Calfa OCR for Armenian](https://calfa.fr/ocr). Specialized models of layout analysis have been developped to extract visual components of each bibliographic records.

<p style="text-align:center;">
<img src="assets/v5_726_1_annt.jpg" style="max-width: 500px;"/>
</p>

A second step involving a name-entity recognition model has been applied to extract proper names, toponyms, and any semantic information.

<p style="text-align:center;">
<img src="assets/v5_726_3_annt.jpg" style="max-width: 500px;"/>
</p>

One of the major obstacles was to work with old scans of poor quality. Despite some blurred areas and a pixelized text, due to prior compressions of the PDF file, the specialized recognition model for damaged printed Armenian documents reaches a mean accuracy of 99.2%, with common mistakes on ambiguous letters and uppercases. Some lines are also missing. Manual proofreading is ongoing. Main metadata (size of the manuscript, number of pages, etc.) have already been proofread.

### How to contribute

Have you found a typo? You need a free GitHub account.

1. Open the record on [catalogs.calfa.fr](https://catalogs.calfa.fr).
2. Press **Correct** next to the text, fix it, then press **Send to GitHub**.
3. GitHub opens a form that is already filled in. Press **Create**.

A robot checks your correction and opens a pull request. An editor compares it with the printed catalogue, then accepts or refuses it. Once accepted, it appears on the site within about five minutes.

For anything else, open an issue with the record number (for example V1091) and a short explanation.

#### For editors

- **Accept:** merge the pull request. **Refuse:** close it. The issue then closes by itself.
- **Files corrected:** the record in `records/`. For volumes 1–6, the source files too (`bibliographic_records_json/` and `bibliographic_records/`).
- **Volume 7:** the files that its records were made from are not in this repository. A new export from them would bring the mistakes back.
- **Older issue:** go to Actions > apply correction > Run workflow, and type the issue number.
- **Issue still open after your decision?** Go to Actions > close correction > Run workflow.

### Catalog statistics

Ongoing

### Licence

The raw data are distributed under [CC BY-NC 4.0 license](https://creativecommons.org/licenses/by-nc/4.0/) (Attribution-NonCommercial).

### How to cite

If you use this repository in your work, please cite it using the following metadata:

```bibtex
@dataset{Calfa_catalog_Venice,
    author = {Calfa},
    title = {{Catalog of Manuscripts of Venice}},
    url = {https://github.com/calfa-co/catalog-manuscripts-venice},
    year = {2024}
}
```

### Acknowledgments

This work was carried out with the support of the Mekhitarists, using the PDF of the Fundamental Scientific Library of NASRA.

<img src="assets/calfa.png" width="8%"/> <img src="assets/logo_mekhitar.png" width="20%"/>