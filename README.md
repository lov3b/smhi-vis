# Smhi Vis

Ett litet skript för att visualisera väderdata från SMHI.

## Krav

Skriptet använder [uv](https://docs.astral.sh/uv/getting-started/installation/).
Du behöver installera _uv_ för att köra projektet.

## Kör

Om du är på Windows kör `smhi-vis.bat`, om du är på macOS/Linux kör `smhi-vis.sh`

```bash
smhi-vis.sh --from 2025-11-01 --to 2026-01-30 --city Linköping
```

![Exempelgraf](/exempel.svg)
