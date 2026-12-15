# LINE-1 long-read run notes (December 13, 2026)

Record of the first LINE-1 run with `count_reps.sh`: settings, decisions, and the exact commands, so the run can be reproduced. No participant IDs or participant counts are recorded here. Those stay inside the All of Us Workbench.

## Goal

Repeat the long-read HERV workflow (September–October 2026) for LINE-1, following Duncan's instructions:

- use `count_reps.sh` instead of `participant_lr.sh`
- test different `chunk_length` values
- use a larger or different cohort than the original 20 participants

## Environment

- Workspace: Autism Team (Copy), JupyterLab app
- Machine: n1-highmem-8 (8 CPUs, ~50 GiB RAM), 500 GB data disk
- samtools / HTSlib 1.24
- Scripts: this repository at commit `dc241df`, unchanged

## Working directory

The LINE-1 run uses a **separate copy** of this folder:

```
~/line1_runs/line1_10Mb_LT7egF/allofus/blat
```

It contains only `M19503.fa` in `hervs/`. Running LINE-1 in the original `~/repos/Autism_Github/allofus/blat` would mix it with the HERV results, for three reasons:

- `count_reps.sh` appends to `results/mismatches_only_<id>.txt`, the same file name `participant_lr.sh` used for HERVs.
- `process_mismatches.sh` summarises every `results/mismatches_only*` file it finds.
- `count_reps.sh` searches for every file in `hervs/`, so all the HERVs would run again.

Confirm the copied scripts match the repository (no output means they match):

```bash
diff -q count_reps.sh ~/repos/Autism_Github/allofus/blat/count_reps.sh
```

Reuse the hg38 files already downloaded for the HERV work (copies only files that aren't already there):

```bash
cp -n ~/repos/Autism_Github/allofus/blat/hg38/* hg38/
```

## Problem: Workbench CLI could not mount resources

### Symptom

Every `wb` command failed, including `wb auth status`, `wb resource mount` and `wb resource mount --id=srwgs`, with:

```
java.io.StreamCorruptedException: invalid stream header: 00000000
  ... bio.terra.cli.cloud.auth.Oauth.getCredentialStore
```

`~/workspace/srwgs` and `~/workspace/shared_files` were missing. Restarting the app didn't help, because buckets are mounted by the CLI at startup. `gsutil` still worked, so the app's Google login was fine and only the CLI's local credential cache was broken.

### Diagnosis (read-only)

```bash
od -An -tx1 -N4 ~/.workbench/AppDefaultCredentialStore     # printed: 00 00 00 00 (a valid file starts with ac ed 00 05)
tr -d '\0' < ~/.workbench/AppDefaultCredentialStore | wc -c   # printed: 0  -> the whole file is zero bytes
df -h ~                                                       # disk was not full
```

### Fix (reversible; no server-side change)

```bash
mv ~/.workbench/AppDefaultCredentialStore ~/.workbench/AppDefaultCredentialStore.corrupt.bak
wb auth status          # -> LOGGED IN
wb resource mount       # -> Successfully mounted workspace bucket resources.
```

To undo, move the `.bak` file back to its original name. This step isn't in the Workbench documentation. It was used because the file couldn't be read at all and is only a local cache. If it happens again and this doesn't fix it, contact Workbench support rather than editing other files under `~/.workbench`.

Also from the Workbench docs: `wb resource mount` fails if `~/workspace` contains anything other than mounted resources.

## Choosing chunk_length

`count_reps.sh` searches each chromosome in chunks of `chunk_length`. Each chunk is extended by the query length, so neighbouring chunks overlap.

Test: the hg38 reference only (public data), chr22, M19503 query. A hit counts as **full-length** if it passes the same filter `find_matches_with_offsets.awk` uses, `matches/qSize > 0.9` and `span < 2 × qSize`. "Distinct full-length" groups full-length hits that start within 1 kb of each other and counts each group once.

| chunk_length | all hits | duplicate hits | full-length | distinct full-length | time (chr22) |
|---|---|---|---|---|---|
| 10,000,000 | 123 | 0 | 15 | 15 | ~4 s |
| 5,000,000 | 225 | 0 | 15 | 15 | 4 s |
| 2,000,000 | 433 | 0 | 15 | 15 | 4 s |
| 1,000,000 | 520 | 0 | 15 | 15 | 5 s |
| 500,000 | 618 | 0 | 16 | 16 | 9 s |
| 250,000 | 660 | 4 | 20 | 20 | 14 s |
| 100,000 | 637 | 18 | 21 | 21 | 28 s |
| 50,000 | n/a | n/a | n/a | 21 | ~1 min |

What the table shows:

- Smaller chunks recover more full-length copies, and the count levels off at 100 kb.
- Possible explanation, not verified: BLAT ignores sequence fragments that occur too many times in the region it searches, so smaller regions let it find more copies of a common repeat like LINE-1.
- Duplicate hits caused by chunk overlap appear at 250 kb and below. On chr22 they are all partial hits below the 90% threshold. `find_matches_with_offsets.awk` only reports full-length hits as insertions or deletions, so these duplicates don't affect the calls.

**First choice: `chunk_length=100000`. Later replaced by `chunk_length=5000000`; see "Restart at 5 Mb" below.** The reference and the participants must use the same value.

### Comparison with Duncan's original filter (`-minScore=5500`)

Duncan's first version of `count_reps.sh` (commit `59fc83d`) passed `-minScore=5500` to BLAT. The current version doesn't. BLAT's score is roughly matching bases + repMatches/2 − mismatches − query gaps − target gaps. That is stricter than the 90% threshold in `find_matches_with_offsets.awk`, which looks at matching bases only. For the 6,061 bp M19503 query, 90% is about 5,455 matching bases.

Same chr22 benchmark files, counted both ways:

| chunk_length | >90% matching bases (current) | BLAT score ≥ 5500 (original) |
|---|---|---|
| 10 Mb – 1 Mb | 15 | 8 |
| 500 kb | 16 | 8 |
| 250 kb | 20 | 8 |
| 100 kb / 50 kb | 21 | 8 |

- With the score filter, the count is the same at every chunk size. That matches Duncan's observation of stability at 5 Mb (he saw 7).
- The extra copies recovered at small chunk sizes all lie between the two filters: more than 90% aligned, but with enough mismatches or gaps to score below 5,500. They are slightly more diverged copies.
- Each Insertion, Deletion and Match line in the results keeps PSL fields 1–18, so the score filter can be applied afterwards and the results reported both ways without re-running. Which filter to use is an open question for Prof. Forough.

```bash
for d in 10Mb 5000000 2000000 1000000 500000 250000 100000 50000; do
  awk -v d=$d '{s=$1+int($3/2)-$2-$5-$7; if(s>=5500)n++} END{print d, "score>=5500:", n+0}' benchmark/$d/*.psl
done
```

Benchmark commands (a single loop equivalent to the separate runs done on the day), run from the LINE-1 folder:

```bash
export chromosomes="chr22" long_reads=1 doblat=1 delete_fasta=1 memlimit=10000000
for cl in 5000000 2000000 1000000 500000 250000 100000 50000; do
  export chunk_length=$cl; mkdir -p benchmark/$cl
  ./count_reps.sh ref > benchmark/$cl/run.log 2>&1
  cp output/ref/ref_chr22_M19503.fa.psl benchmark/$cl/
done
# distinct full-length hits per chunk size
for d in benchmark/*/; do
  awk '$1/$11>0.9 && ($17-$16)<2*$11' $d/*.psl | sort -k16,16n | awk -v d=$d '{if(NR==1||$16-p>1000)c++; p=$16} END{print d, c+0}'
done
```

## Whole-genome reference

```bash
source ./all_chromosomes.sh
export chunk_length=100000 male=1 long_reads=1 doblat=1 delete_fasta=1 memlimit=10000000
nohup ./count_reps.sh ref > ref_wholegenome.log 2>&1 &
```

Result (100 kb run): all 24 chromosomes processed. hg38 contains **3,927 full-length LINE-1 copies** (M19503, >90%), and the de-duplicated count is the same 3,927, so there are no duplicate full-length hits.

```bash
cat output/ref/*.psl | awk '$1/$11>0.9 && ($17-$16)<2*$11' | wc -l
cat output/ref/*.psl | awk '$1/$11>0.9 && ($17-$16)<2*$11' | sort -k14,14 -k16,16n \
  | awk '{if(NR==1||$14!=c||$16-p>1000)n++; c=$14; p=$16} END{print n}'
```

## Cohorts

Built in the Workbench Data Explorer:

- **ASD:** condition = any autism diagnosis code (autism spectrum disorder, infantile autism, Asperger's disorder, and the related codes), AND Long Read WGS.
- **non-ASD:** those same autism codes excluded, AND Long Read WGS.

For each cohort, a data snapshot was saved with person data only, as CSV, unzipped, to a new bucket:

- `ASD_lr_person`
- `nonASD_lr_person`

Then run `wb resource mount`.

Snapshot columns: `person_id`, `sex_at_birth` (numeric concept codes) and `T_DISP_sex_at_birth` (text labels). Code-to-label mapping, checked in the data:

| code | label |
|---|---|
| 45880669 | Male |
| 45878463 | Female |
| 1585849 | None Of These |
| 1177221 | I prefer not to answer |
| 46273637 | Intersex |
| 903096 | Skip |

Use the label column, not the codes.

## Participant ID lists: `make_id_lists.py`

The script reads both snapshots plus the long-read manifest and writes:

- `ids_ASD_males.txt`
- `ids_ASD_females.txt`
- `ids_nonASD_males.txt`
- `ids_nonASD_females.txt`

On screen it prints counts only, never IDs. Rules:

- **Sex:** only `T_DISP_sex_at_birth` of Male or Female is kept. The pipeline's `male` setting is either/or, so Intersex, None Of These, I prefer not to answer and Skip are excluded.
- **Long-read data:** only participants whose v9 long-read manifest entry has a haplotype path (field 8 not empty or NA) are kept. That's the same check `count_reps.sh` makes. A noticeable number of cohort members had no such entry.
- **Non-ASD sample:** a random sample (seed 42) of `NONASD_TOTAL` participants, split between males and females in the same proportion as the ASD group. Anyone in both cohorts is removed from the non-ASD pool. Without `NONASD_TOTAL`, the script samples `RATIO` non-ASD per ASD participant instead (default 1).

```bash
cp ~/repos/Autism_Github/allofus/blat/make_id_lists.py .   # once this branch is merged and pulled
NONASD_TOTAL=50 python3 make_id_lists.py
cat ids_nonASD_*.txt | wc -l      # 50
```

Don't copy the printed counts outside the Workbench. Counts from 1 to 19 can't be shared under All of Us rules.

## Participant runs

The run lists alternate ASD and non-ASD, so partial results always include both groups:

```bash
paste -d'\n' ids_ASD_males.txt ids_nonASD_males.txt | grep -v '^$' > run_males.txt
paste -d'\n' ids_ASD_females.txt ids_nonASD_females.txt | grep -v '^$' > run_females.txt
```

Males run first, then females, 4 at a time. Memory is capped at 10 GB each, so the worst case is 40 of ~50 GiB.

```bash
# current run (5 Mb): reference first, then males, then females
nohup sh -c 'export chunk_length=5000000 long_reads=1 doblat=1 delete_fasta=1 memlimit=10000000; . ./all_chromosomes.sh; export male=1; ./count_reps.sh ref > ref_wholegenome.log 2>&1; xargs -n 1 -P 4 ./count_reps.sh < run_males.txt; . ./all_female_chromosomes.sh; export male=0; xargs -n 1 -P 4 ./count_reps.sh < run_females.txt' > participants.log 2>&1 &
```

Monitoring (read-only):

```bash
ps aux | grep -c "[c]ount_reps.sh"                    # 6 = 4 participants + 2 helper processes
grep -vc '^ref$' participant_completed                 # participants finished so far
```

`count_reps.sh` adds a line to `participant_completed` at the end of **every** run, reference runs included, which add the line `ref`. So don't count lines with `wc -l`; that also counts the 9 reference runs done on December 13. Use the `grep -v '^ref$'` version above.

Once participants start finishing, check that each one produced matches. This should print 0:

```bash
for id in $(grep -v '^ref$' participant_completed); do grep -q "^Match" results/mismatches_only_$id.txt 2>/dev/null || echo x; done | wc -l
```

If the run is interrupted, remove the IDs already in `participant_completed` from the run lists and start it again, as described in the README. Participants that were partway through also need their partial files cleared first, because `count_reps.sh` appends to `results/mismatches_only_<id>.txt` and reuses any genome file already in `data/<id>/`.

## Open questions (sent to Duncan, December 13, 2026)

1. Should we count only near-full-length copies (>90%), or also look at 5′-truncated copies?
2. Is a 50-person, sex-proportional control sample enough, or should it be larger or matched on age or ancestry?
3. Should participants excluded by sex at birth be included later, using sex inferred from chrY coverage?
4. Should the non-ASD group also exclude other neurodevelopmental diagnoses, such as intellectual disability or ADHD?

Duncan's answers (December 13, 2026):

1. His original LINE-1 runs used `-minScore=5500`, which also skips truncated copies, and he thinks something like that is appropriate. Whether to count truncated LINE-1s: ask Prof. Forough.
2. The larger the sample the better, and matching on other characteristics where possible is worthwhile.
3. Inferring sex: his notes mention `samtools idxstats` (per-chromosome read counts from the BAM index).
4. Excluding other neurodevelopmental diagnoses: ask Prof. Forough.

## Restart at 5 Mb (December 13, 2026)

The first participant run used `chunk_length=100000`. The first batch of participants finished in about 2 h 10 min (4 at a time), and every one produced Match lines. But their BLAT output contained **188 duplicate full-length hits**: two full-length hits on the same chromosome copy starting within 1 kb of each other. The reference had none at 100 kb. Duplicates come from the overlap between neighbouring chunks, so smaller chunks produce more of them. A duplicate participant hit can become a false "Insertion": the first copy pairs with the reference hit, and the second has no partner left.

Duncan's original `-minScore=5500` filter gives the same count at every chunk size (see above), and he found 5 Mb stable. So the run was restarted at **`chunk_length=5000000`**, which has about 50 times fewer chunk boundaries.

Steps taken:

```bash
# 1. stop the run (needed pkill -9 for the last few processes)
pkill -9 -f "count_reps.sh"; pkill -9 -f "samtools consensus"; pkill -9 -f "hervs/M19503.fa"
ps aux | grep -cE "[c]ount_reps|[s]amtools consensus|[h]ervs/M19503"     # 0
# 2. move the 100 kb outputs aside (nothing deleted). Genome files of finished participants stay in data/ and are reused
mkdir -p old_100kb/data_partial
for d in data/*; do id=$(basename "$d"); grep -qx "$id" participant_completed || mv "$d" old_100kb/data_partial/; done
mv results output participant_completed ref_wholegenome.log participants.log old_100kb/
rm -f *_soft.sam *_hard.sam *_hard.bam *_hard.bam.bai
# 3. restart: the "current run" command in "Participant runs" above
```

Duplicate check for finished participants. It works per chromosome copy, prints one total for all finished participants, and should be close to 0:

```bash
for id in $(grep -v '^ref$' participant_completed); do for f in output/$id/*/*.psl; do awk '$1/$11>0.9 && ($17-$16)<2*$11 {print $16}' "$f" | sort -n | awk '{if(NR>1 && $1-p<=1000) d++; p=$1} END{print d+0}'; done; done | awk '{s+=$1} END{print s+0}'
```

Check whether insertion calls sit next to a matched hit, which would suggest they are duplicates. It prints totals only:

```bash
for id in $(grep -v '^ref$' participant_completed); do
  f=results/mismatches_only_$id.txt
  awk 'NR==FNR {if ($1=="Match") m[$16" "$22]=m[$16" "$22]" "$18; next}
       $1=="Insertion" {n++; split(m[$15" "$21], a, " "); for (i in a) if ((a[i]-$17)^2 <= 1000000) {d++; break}}
       END {print n+0, d+0}' "$f" "$f"
done | awk '{n+=$1; d+=$2} END {print "insertions:", n, " next_to_a_matched_hit:", d}'
```

## App restart and participants with two manifest rows (December 14, 2026)

The Jupyter app restarted at about 15:03 UTC on December 14. That stops anything running inside the app, `nohup` included. By then most males were finished and no females had started. The participants that hadn't finished were listed, their partial files moved to `old_interrupted/`, and the run restarted. The reference didn't need to be re-run.

```bash
grep -vxFf participant_completed run_males.txt > remaining_males.txt
mkdir -p old_interrupted
for id in $(cat remaining_males.txt); do [ -d data/$id ] && mv data/$id old_interrupted/data_$id; [ -f results/mismatches_only_$id.txt ] && mv results/mismatches_only_$id.txt old_interrupted/; [ -d output/$id ] && mv output/$id old_interrupted/output_$id; done
nohup sh -c 'export chunk_length=5000000 long_reads=1 doblat=1 delete_fasta=1 memlimit=10000000; . ./all_chromosomes.sh; export male=1; xargs -n 1 -P 4 ./count_reps.sh < remaining_males.txt; . ./all_female_chromosomes.sh; export male=0; xargs -n 1 -P 4 ./count_reps.sh < run_females.txt' > participants2.log 2>&1 &
```

**Two manifest rows.** A few participants, in both the male and female lists, have **two rows** in the v9 long-read manifest: the first with `NA` as the haplotype path, the second with the real path. `count_reps.sh` reads only the first matching row (`check_long_read_bam_exists`), so these participants fail with "lrWGS not found" even though they have data. `make_id_lists.py` accepts a participant if any row has a path, which is why they were in the run lists.

For now these participants are not processed. Their IDs are saved inside the Workbench in `multi_row_first_NA.txt`, so they can be run separately later:

```bash
for id in $(cat run_males.txt run_females.txt); do awk -v p=$id '$1==p{n++; if(n==1) f=$8} END{if(n>1 && (f=="NA"||f=="")) print p}' ~/workspace/srwgs/v9/wgs/long_read/manifest.tsv; done > multi_row_first_NA.txt
```

Open questions for Duncan:

- Why do some participants have two rows? It might be a re-sequenced or newer sample.
- Should `check_long_read_bam_exists` skip `NA` rows? For example, add `&& $8 != "NA"` to its awk condition.

## First results (December 15, 2026)

The 5 Mb run finished for every participant except the few with two manifest rows (see above). Those fail with "lrWGS not found", which is why `xargs` ended with "Exit 123". No other errors appeared in the log: "Did not find", "Skipping blat", "Killed" and "rror" were all 0. Every finished participant has at least one Match.

**Duplicates at 5 Mb.** There are 50 duplicate full-length hits across all finished participants, against 188 from only 4 participants at 100 kb. All 50 start within 7 kb after a multiple of 5 Mb, so they all come from chunk overlaps, and none are elsewhere. None became a false insertion call: 0 of 21,999 insertion calls sit next to a matched hit. Checks used:

```bash
# duplicates at a chunk boundary vs elsewhere
for id in $(grep -v '^ref$' participant_completed); do for f in output/$id/*/*.psl; do awk '$1/$11>0.9 && ($17-$16)<2*$11 {print $16}' "$f" | sort -n | awk '{if(NR>1 && $1-p<=1000){ if($1%5000000<7000) b++; else o++ } p=$1} END{print b+0, o+0}'; done; done | awk '{b+=$1; o+=$2} END{print "at_chunk_boundary:", b, " elsewhere:", o}'
```

**Summary.** `process_mismatches.sh` writes `mismatches.txt`. That file lists participant IDs and per-participant counts, so it stays in the Workbench and shouldn't be printed. Only the totals were looked at:

```bash
[ -e mismatches.txt ] && echo "mismatches.txt already exists, not overwriting" || ./process_mismatches.sh
grep "Distinct" mismatches.txt; grep -E "^(Insertions|Deletions) " mismatches.txt
```

| | Calls (all haplotypes) | Distinct events |
|---|---|---|
| Insertions | 21,999 | 2,593 |
| Deletions | n/a | 951 |

**ASD vs non-ASD (descriptive only, no statistical test yet).** These are mean calls per finished participant, with both haplotypes counted:

| Group | Mean insertions | Mean deletions |
|---|---|---|
| ASD | 257.3 | 259.1 |
| non-ASD | 271.0 | 262.0 |

Group sizes are left out here, because together with the planned sizes they would reveal how many participants were skipped, which is a count under 20. The command counts only participants in `participant_completed`. A first version also counted the skipped participants, whose results files are empty, and that lowered the means.

```bash
for g in ASD nonASD; do cat ids_${g}_males.txt ids_${g}_females.txt | while read id; do f=results/mismatches_only_$id.txt; grep -qx "$id" participant_completed && [ -f "$f" ] && echo "$(grep -c '^Insertion' $f) $(grep -c '^Deletion' $f)"; done | awk -v g=$g '{n++; i+=$1; d+=$2} END{printf "%s n=%d mean_insertions=%.1f mean_deletions=%.1f\n", g, n, i/n, d/n}'; done
```

**Caution.** About 250 full-length insertions and 250 deletions per participant seems high to me. Some of these calls may be artifacts rather than real differences. For example, the same element might be counted more than once, or an element might be missing because of gaps in the haplotype assemblies. This hasn't been checked. It should be looked at with Duncan, and with `examine_insertion.sh` and `examine_deletion.sh`, before the ASD and non-ASD numbers are interpreted.

## Known issues in `count_reps.sh` (not changed)

- **Duplicate hits:** overlapping chunks can report the same element twice. At 100 kb this produced 188 duplicate full-length hits in the first batch of participants, though none in the reference. Use large chunks (5 Mb), and run the duplicate check above before summarising.
- **Two manifest rows:** only the first matching manifest row is read, so participants whose first row is `NA` are skipped. See above.
- **Error message typo:** line 9 uses `$pariticipant_id`, so the "lrWGS not found" message prints a blank ID.
- **Sex-chromosome check (line 270):** `[ $male = 1 ] && [ chrX ] || [ chrY ]` sends chrY to the male path even for females. It's harmless as long as female runs use `all_female_chromosomes.sh`, which has no chrY.

## Next steps

- Ask Duncan whether about 250 insertions and 250 deletions per participant is plausible, or points to artifacts.
- Spot-check some insertion and deletion calls with `examine_insertion.sh` and `examine_deletion.sh`.
- Optionally, re-summarise with only hits of BLAT score 5500 or more (Duncan's original filter).
- Run the participants with two manifest rows once Duncan decides how the script should handle them.
- Once the calls look trustworthy, test ASD vs non-ASD statistically, taking sex into account. Share only aggregate numbers of 20 or more.
