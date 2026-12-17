"""Write a synthetic, indented BOM to stdout: python benchmarks/generate_bom.py 10000 > bom.csv."""

import argparse
import csv
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lines", type=int, help="number of BOM lines, excluding the header")
    args = parser.parse_args()
    if args.lines < 1:
        parser.error("lines must be positive")

    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["Level", "Item ID", "Revision", "Name", "Find No", "Quantity", "UoM", "Release Status", "Has Design"])
    out.writerow([0, "ROOT", "A", "Top assembly", "", "", "", "Released", "Yes"])
    for i in range(args.lines - 1):
        assembly, slot = divmod(i, 101)
        if slot == 0:
            out.writerow([1, f"A-{assembly}", "A", "Assembly", assembly + 1, 1, "EA", "Released", "Yes"])
        else:
            part = "BOLT" if slot == 100 else f"P-{i}"
            out.writerow([2, part, "A", "Component", slot, 2, "EA", "Released", "Yes"])


if __name__ == "__main__":
    main()
