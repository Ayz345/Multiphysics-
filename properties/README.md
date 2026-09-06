# Property data

Anything dropped in here is loaded at start-up and **outranks the values built
into `g4props.py`** - somebody who measured their own material, or ran a
simulation for it, knows more about it than a handbook average does.

One JSON file per source. The format:

```json
{
  "format": "g4props/1",
  "source": "our own dilatometry, March 2026",
  "substances": {
    "Zircaloy-4": {
      "conductivity": {
        "T": [300, 500, 700, 900, 1100],
        "values": [12.7, 14.5, 16.5, 19.0, 22.1],
        "source": "MATPRO-type correlation",
        "note": "Unirradiated. Hydriding lowers this."
      },
      "poisson_ratio": 0.37
    }
  }
}
```

A property is either **a curve** - `T` in kelvin and `values` in the property's
own unit, interpolated linearly and clamped at the ends - or **a single
number**, used at every temperature.

Names must match a substance the app knows: a molecule from the Molecules step,
or one of the ready-made materials. A name nothing recognises is loaded and
never asked for, which is silent, so check the spelling.

Units are the ones `g4props.PROPERTIES` lists: W/m/K, J/kg/K, K, 1/K, Pa, ohm.m,
Pa.s, eV. Nothing converts for you.

## Where to get the data

Handbooks and datasheets for the ordinary properties; a fuel performance code
or a materials database for the temperature curves; your own measurements where
the answer turns on one. For cross sections nothing is needed - the app sums
them from the isotopic composition it already knows.
