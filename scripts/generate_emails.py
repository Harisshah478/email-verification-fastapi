"""Generate a sample CSV of emails (default 10,000) for testing bulk import.

Usage:  python scripts/generate_emails.py [count] [output.csv]
"""
import csv
import random
import sys

FIRST = ["ali", "sara", "ahmed", "fatima", "john", "emma", "omar", "ayesha", "david", "zain",
         "hina", "usman", "maria", "bilal", "noor", "james", "hamza", "amna", "lucas", "sana"]
LAST = ["khan", "shah", "ahmed", "smith", "malik", "brown", "raza", "butt", "jones", "iqbal"]
GOOD = ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "protonmail.com"]
DISPOSABLE = ["mailinator.com", "yopmail.com", "10minutemail.com"]
FAKE = ["nodomain-xyz-123.com", "invalid-mailhost-abc.net"]
ROLES = ["info", "admin", "support", "sales"]
BROKEN = ["plainaddress", "missing-at.com", "@nouser.com", "two@@at.com", "space in@mail.com"]


def make_email(rng: random.Random, i: int) -> str:
    roll = rng.random()
    if roll < 0.04:
        return rng.choice(BROKEN) + str(i) if roll < 0.02 else f"user{i}@@bad.com"
    if roll < 0.08:
        return f"{rng.choice(FIRST)}{i}@{rng.choice(DISPOSABLE)}"
    if roll < 0.11:
        return f"{rng.choice(FIRST)}{i}@{rng.choice(FAKE)}"
    if roll < 0.14:
        return f"{rng.choice(ROLES)}@company{i}.com"
    sep = rng.choice([".", "_", ""])
    return f"{rng.choice(FIRST)}{sep}{rng.choice(LAST)}{i}@{rng.choice(GOOD)}"


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 10_000
    out = sys.argv[2] if len(sys.argv) > 2 else "sample_emails.csv"
    rng = random.Random(42)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["email"])
        for i in range(count):
            w.writerow([make_email(rng, i)])
    print(f"Wrote {count} emails to {out}")


if __name__ == "__main__":
    main()
