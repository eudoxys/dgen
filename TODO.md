# Model

- [x] EIA-861M state small-scale solar by sector (see `dgen.smallscale`)

- [x] County allocation by OEDI roof area, housing units and floor area, with caller weights (see `dgen.allocation`, `dgen.rooftop`)

- [x] PVWatts hourly shape with the REGROW settings (see `dgen.pvwatts`)

- [x] Monthly rescaling to EIA and scaling report (see `dgen.dg.DG.scaling`)

- [x] OEDI roof tilt and aspect mix for covered counties (see `dgen.rooftop`, `dgen.pvwatts.pvwatts_mix`)

- [ ] Review the 25% coverage threshold (DESIGN open question 4)

- [ ] Archive the OEDI partition summaries so users don't rebuild them

- [x] NSRDB wind speed from `weather.Weather` for cell temperature (see `dgen.pvwatts`)

# Integration

- [x] `DG.merge` puts a sector's DG into a `loads` frame

- [ ] `loads` `Residential`/`Commercial` use `dgen` in place of ResStock/ComStock PV (PR in `eudoxys/loads`)

- [ ] Build the WECC 2018-2022 cache and add it to the Eudoxys data archive

# Validation

- [x] Alameda CA 2018 against EIA and ResStock (see `dgen/_validate/README.md`)

- [ ] More counties and years; an independent county DG source

# Release

- [ ] First release `26.12.0`
