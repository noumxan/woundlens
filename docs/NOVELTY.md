# What is new here, and what is not

Checked on 22 December 2026 by searching papers and public product pages. "Not found" means a search did not find it. It does not prove that nobody has done it.

## The claim

> Before WoundLens shows a nurse that a wound changed, it checks that the two photos can be compared, then gives the chance that the change is real for those two photos. The rules, limits and test results behind both are open.

Each part has been done before. I did not find a public wound tool that puts them together at the bedside.

| Part | Who has done it | What WoundLens adds |
|---|---|---|
| Measuring wounds from a photo with a marker | Many products and papers | Area from the marker's 3D position, tested against two simpler methods |
| Photo quality feedback | [Tested in a randomised trial of home wound photos](https://www.researchgate.net/publication/353606856) | A second check: can *this pair* be compared? |
| Knowing how much change is just error | [Minimal detectable change for a wound app, one figure for everyone](https://mhealth.jmir.org/2021/2/e26443/XML) | A probability for each visit, from that photo's own angle, distance and outline |
| Clinicians disagree about wound edges | [Measured before](https://www.nature.com/articles/s41598-025-06703-5) | Uses the measured disagreement at the bedside, and compares visits through one tracer |
| Uncertainty in wound outlines | [Reported in research](https://arxiv.org/abs/2508.03758) | The uncertainty decides what the nurse sees |
| Prediction ranges with a stated hit rate | [Used in other medical imaging](https://arxiv.org/abs/2505.22764) | Tested outside its training clinic, where it fails, and reported |
| Sepsis scoring | NEWS2 and NICE NG253 | Never uses the photo, and names missing observations instead of assuming they are normal |

## Smaller ideas worth defending

- A failed photo stays on the record but never becomes the baseline for the next visit.
- The outline the nurse drew and the outline the model found are compared, so a large disagreement is raised.
- Every audit entry is locked to the one before it, so a quiet edit shows up.
- The model lab publishes where the models fail, inside the product.

## What not to claim

- "First", "never done before" or "patentable". Only a professional search can support those.
- That it beats Isla. Isla is used in the NHS, has UKCA Class I marking and trial evidence. WoundLens has neither.
- That it improves healing or saves money. Nothing here has been tested on patients.

## If this becomes a company

Publishing an idea can end the chance to patent it. In the UK and Europe an invention normally has to be secret until the application is filed. This repository is public, so ask the university's enterprise team who owns the work and what is still protectable.
