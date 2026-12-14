# Builds LINE-1 participant ID files from the two person snapshots.
# Writes ids_ASD_males.txt, ids_ASD_females.txt, ids_nonASD_males.txt, ids_nonASD_females.txt
# Prints counts only (never IDs).
import csv, glob, os, random, sys

RATIO = float(os.environ.get("RATIO", "1"))   # non-ASD per ASD participant, per sex
SEED = 42
HOME = os.path.expanduser("~")
WS = os.environ.get("WS", HOME + "/workspace")
MANIFEST = WS + "/srwgs/v9/wgs/long_read/manifest.tsv"

def one_file(pattern):
    files = glob.glob(pattern)
    if len(files) != 1:
        sys.exit("Expected exactly 1 file matching %s, found %d" % (pattern, len(files)))
    return files[0]

def norm(pid):
    pid = pid.strip()
    return pid[:-2] if pid.endswith(".0") else pid

# Same test count_reps.sh uses: awk whitespace field 8 (hap1) not empty / NA
lr = set()
with open(MANIFEST) as f:
    for line in f:
        cols = line.split()
        if len(cols) >= 8 and cols[7] not in ("", "NA"):
            lr.add(norm(cols[0]))

def load(path, label):
    with open(path, newline="") as f:
        r = csv.DictReader(f)
        heads = r.fieldnames or []
        pid = next((c for c in heads if c.lower() == "person_id"), None)
        # sex_at_birth holds concept ID numbers; T_DISP_sex_at_birth holds the words (Male, Female, ...)
        sex = next((c for c in heads if c.lower() == "t_disp_sex_at_birth"), None)
        if not pid or not sex:
            sys.exit("%s: person_id / T_DISP_sex_at_birth column not found. Headings: %s" % (label, heads))
        out = {"male": set(), "female": set()}
        n = other = no_lr = 0
        for row in r:
            n += 1
            s = row[sex].strip().lower()
            if s not in out:
                other += 1
                continue
            p = norm(row[pid])
            if p not in lr:
                no_lr += 1
                continue
            out[s].add(p)
    if not out["male"] and not out["female"]:
        sys.exit("%s: no Male/Female participants found - stopping, check the sex column" % label)
    print("%-7s rows=%d  sex_not_male_female=%d  no_longread_in_manifest=%d  males=%d  females=%d"
          % (label, n, other, no_lr, len(out["male"]), len(out["female"])))
    return out

asd = load(one_file(WS + "/ASD_lr_person/*data_person*.csv"), "ASD")
non = load(one_file(WS + "/nonASD_lr_person/*data_person*.csv"), "nonASD")

# NONASD_TOTAL: fixed total non-ASD sample, split between sexes in the same proportion as the ASD group
TOTAL = os.environ.get("NONASD_TOTAL")
want = {}
if TOTAL:
    nm, nf = len(asd["male"]), len(asd["female"])
    want["male"] = int(round(int(TOTAL) * nm / float(nm + nf)))
    want["female"] = int(TOTAL) - want["male"]
rng = random.Random(SEED)
for sex, word in (("male", "males"), ("female", "females")):
    a = sorted(asd[sex])
    pool = sorted(non[sex] - asd[sex])
    k = min(len(pool), want[sex] if TOTAL else int(round(RATIO * len(a))))
    ctrl = sorted(rng.sample(pool, k))
    for name, ids in (("ids_ASD_%s.txt" % word, a), ("ids_nonASD_%s.txt" % word, ctrl)):
        with open(name, "w") as f:
            f.write("".join(i + "\n" for i in ids))
    print("%-7s ASD=%d  nonASD_sampled=%d (pool %d, ratio %g, seed %d)" % (sex, len(a), k, len(pool), RATIO, SEED))
