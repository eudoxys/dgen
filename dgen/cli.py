"""Command line interface

See `dgen` for the command syntax.

Examples
--------

    dgen print -S CA -C Alameda -Y 2018 -s residential -o alameda_dg.csv

writes the 2018 hourly residential DG of Alameda County CA to
`alameda_dg.csv`, and

    dgen scaling -S CA -C Alameda -Y 2018 -s residential

prints the monthly comparison of the PVWatts simulation with EIA

                         capacity_MW  simulated_MWh   actual_MWh  scaling
    month   sector
    2018-01 residential   174.640322   19009.102776  17381.95850  0.91440
    2018-02 residential   177.152027   21749.689096  19317.62600  0.88818
    ...
"""

import sys
import argparse
import logging
import warnings

import pandas as pd

_logger = logging.getLogger(__file__)

def main(argv:list[str]|None=None) -> int:
    """Command line entry point

    Arguments
    ---------

      - `argv`: command line arguments (default `sys.argv[1:]`)

    Returns
    -------

      - `int`: exit code (0 on success)
    """
    # pylint: disable=import-outside-toplevel
    from dgen import __version__
    from dgen.dg import DG, SECTORS, compile as dg_compile

    parser = argparse.ArgumentParser(prog="dgen",
        description="County-level hourly distributed generation (small-scale solar)",
        epilog="See https://www.eudoxys.com/dgen for full documentation.")
    parser.add_argument("command",choices=["print","scaling","compile"],
        help="print hourly county DG, print its monthly scaling, or compile a region")
    parser.add_argument("--version",action="version",version=f"%(prog)s {__version__}")
    parser.add_argument("-d","--debug",action="store_true",help="enable debug logging and traceback on exceptions")
    parser.add_argument("-w","--warning",action="store_true",help="enable warning messages from python")
    parser.add_argument("-S","--state",help="state abbreviation (print, scaling)")
    parser.add_argument("-C","--county",help="county name (print, scaling)")
    parser.add_argument("-Y","--year",default="2018",help="year or comma-separated years (default 2018)")
    parser.add_argument("-s","--sector",choices=list(SECTORS),help="only this sector")
    parser.add_argument("-R","--region",default="WECC",help="NERC regional entity (compile, default WECC)")
    parser.add_argument("-o","--output",help="output CSV file (default prints to stdout)")
    parser.add_argument("--refresh",action="store_true",help="regenerate cached results")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING)
    if not args.warning:
        warnings.simplefilter("ignore")

    try:
        years = [int(x) for x in str(args.year).split(",")]
        if args.command == "compile":
            data = dg_compile(args.region,years=years,sector=args.sector,refresh=args.refresh)
        else:
            if not args.state or not args.county:
                raise ValueError(f"{args.command} needs -S STATE and -C COUNTY")
            dg = DG(args.state,args.county,years,refresh=args.refresh)
            if args.command == "print":
                data = dg if args.sector is None else dg[[f"elec_dg_{args.sector}_MW"]]
            else:
                data = dg.scaling
                if args.sector is not None:
                    data = data.xs(args.sector,level="sector",drop_level=False)
        if args.output:
            data.to_csv(args.output,index=True,header=True,
                compression="gzip" if args.output.endswith(".gz") else None)
        else:
            with pd.option_context("display.width",None,"display.max_rows",20):
                print(data)
        return 0
    except Exception as err: # pylint: disable=broad-exception-caught
        if args.debug:
            raise
        print(f"ERROR [dgen]: {err}",file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
