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

## Fluid properties inside a network FMU (stage 7b, M3)

A network model adopted through FMI (`flow_network.fmu`) carries its own fluid properties: they are the exporting
tool's medium model, compiled into the FMU, and nothing in this folder or in `g4props.py` reaches them.

- The shipped loop (`examples/engines/natural_loop/`) uses its own `LinearWater`: a liquid whose density falls
  linearly with temperature (1000 kg/m3 at 0 C, 970 at 100 C), cp 4180 J/kg/K and viscosity 1.0e-3 Pa s constant -
  **a linear fit, not water**, chosen so the loop's circulation rate has an exact closed form. Against CoolProp 8.0.0's
  water at 293-313 K (measured, stage7b_measurements/m3/P7): density -0.42 to -0.46 %, cp within 0.1 %, viscosity
  up to +53 %, the density's slope 0.3 against water's 0.21-0.38 kg/m3/K.
- The same loop with the library's IF97 water (`Modelica.Media.Water.StandardWater`) is **refused by the app**: the
  library will not build it with steady mass, and built with its mass dynamics it has 41 event indicators and 218
  discrete variables (the medium's phase), and the block handles no events, whatever an FMU declares - event
  handling is a build of its own with its own sealed check, not in 7b. Its
  comparison against CoolProp therefore does not run. CoolProp is installed in the engines' environment and used by
  no domain.
