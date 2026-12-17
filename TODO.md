# Model

- [x] EIA-861M state small-scale solar by sector (see `dgen.smallscale`)

- [x] County allocation by population share, with caller weights (see `dgen.population`, `dgen.dg.DG`)

- [x] PVWatts hourly shape with the REGROW settings (see `dgen.pvwatts`)

- [x] Monthly rescaling to EIA and scaling report (see `dgen.dg.DG.scaling`)

- [ ] Decide the default county share (DESIGN open question 1)

- [ ] Sector-specific panel orientation (DESIGN open question 2)

- [ ] NSRDB wind speed in `weather.Weather` for cell temperature (DESIGN open question 3)

# Integration

- [x] `DG.merge` puts a sector's DG into a `loads` frame

- [ ] `loads` `Residential`/`Commercial` use `dgen` in place of ResStock/ComStock PV (PR in `eudoxys/loads`)

- [ ] Build the WECC 2018-2022 cache and add it to the Eudoxys data archive

# Validation

- [x] Alameda CA 2018 against EIA and ResStock (see `dgen/_validate/README.md`)

- [ ] More counties and years; an independent county DG source

# Release

- [ ] First release `26.12.0`
