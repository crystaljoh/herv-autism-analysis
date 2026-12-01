# field in PSL format
#  1 matches - Number of matching bases that aren't repeats.
#  2 misMatches - Number of bases that don't match.
#  3 repMatches - Number of matching bases that are part of repeats.
#  4 nCount - Number of 'N' bases.
#  5 qNumInsert - Number of inserts in query.
#  6 qBaseInsert - Number of bases inserted into query.
#  7 tNumInsert - Number of inserts in target.
#  8 tBaseInsert - Number of bases inserted into target.
#  9 strand - defined as + (forward) or - (reverse) for query strand.
# 10 qName - Query sequence name.
# 11 qSize - Query sequence size.
# 12 qStart - Alignment start position in query.
# 13 qEnd - Alignment end position in query.
# 14 tName - Target sequence name.
# 15 tSize - Target sequence size.
# 16 tStart - Alignment start position in target.
# 17 tEnd - Alignment end position in target.
# 18 blockCount - Number of blocks in the alignment.
# 19 blockSizes - Comma-separated list of sizes of each block.
# 20 qStarts - Comma-separated list of start position of each block in query.
# 21 tStarts - Comma-separated list of start position of each block in target.

{
    header_lines_to_skip = 5
    # second file is participant
    if (FNR <= header_lines_to_skip) next
    $16 = $16 + offset
    $17 = $17 + offset
    print $0
}
