`worldbank_synthetic.json` is **synthetic** test data in the World Bank API record
shape (linear series with a few gaps). It is not real World Bank statistics — it
exists so the full fetch → analyze → report pipeline can run offline in tests/CI
via `WORLD_BANK_FIXTURE`.
