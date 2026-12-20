# Data notice

`floor_rows.json` holds 81 rows copied from the train split of
[LeagueLabs/synth-health-guardrails](https://huggingface.co/datasets/LeagueLabs/synth-health-guardrails)
at revision `7a52ea0` (`7a52ea0ed6475e8111fd00f605951b12bec06cd9`). For each row it keeps the row id,
the category and severity labels, the protected check and the member message (`final_text`).
Every message is synthetic.

The data is licensed under the Community Data License Agreement, Permissive, Version 2.0
(CDLA-Permissive-2.0). The full licence text is in `DATA_LICENSE.txt` next to this file.
League Labs requests a citation of the dataset as a scholarly norm.

`calls.jsonl` holds model outputs computed from these rows (Results under the licence). It stores
row ids, not message texts.

The dataset card asks that the following attribution and non-endorsement statement be retained
in any use of the dataset. It is quoted unchanged.

> **Data Source & Attribution**
>
> - Synthetic samples are derived from population-health statistics published
>   in **CDC PLACES: Local Data for Better Health**, a U.S. public-domain
>   dataset. **Source: CDC.** Underlying prevalence statistics were developed by
>   the U.S. Centers for Disease Control and Prevention (CDC), ATSDR, and/or HHS.
> - The substantive content of the CDC source statistics has not been altered;
>   they are used only to inform the distribution of synthetically generated
>   samples. The CDC source material is available at no charge:
>   https://www.cdc.gov/places
>
> **Non-endorsement.** Reference to specific commercial products, manufacturers,
> companies, or trademarks does not constitute their endorsement or
> recommendation by the U.S. Government, Department of Health and Human
> Services, or Centers for Disease Control and Prevention. Use of CDC material —
> including any links to CDC/ATSDR/HHS websites — does not imply endorsement by
> CDC, ATSDR, HHS, or the U.S. Government of League, its products, services, or
> enterprise.
