# 2026 PA general election results (legislature)

**One-line summary:** Unofficial winners of all 228 Pennsylvania legislative races on the Nov 3, 2026 ballot (203 House, 25 Senate), with each seat's 2025–26 incumbent and whether the seat held or flipped.

> **Unofficial.** These are MultiState's results as of 2026-11-10, not certified returns. The three House races MultiState was still counting (HD-41, 143, 147) were filled in on 2026-12-01 from palegis's 2027–28 roster of seated members. Replace `result_status = "unofficial"` seat by seat once the Department of State certifies.

## Source

- **Original source:** MultiState, [Pennsylvania 2026 Election Results](https://www.multistate.us/elections/results/pennsylvania-2026), which cites Inquirer, WHYY and Spotlight PA reporting
- **Pulled on:** 2026-11-10
- **Geography:** Pennsylvania House (203 seats) and Senate (the 25 even-numbered seats were up)
- **Time period covered:** 2026 general election

## Processing

Parsed from the page's legislative results table into one record per race, and joined to [`legislators-2025-2026`](../legislators-2025-2026/) for the prior incumbent and party. `outcome` is derived by comparing the winner's party with the prior incumbent's party. This is a [gitsheet](../../../docs/gitsheets.md): one record per seat in `records/<chamber>/<district>.toml`, validated by `.gitsheets/pa-election-2026-results.toml`.

## Files

| File | Format | Description |
|---|---|---|
| `records/house/*.toml`, `records/senate/*.toml` | TOML | 228 records: 203 House, 25 Senate |

## Fields

| Field | Description |
|---|---|
| `chamber`, `district` | Seat |
| `winner`, `winner_party` | As MultiState gives them; absent where the count is unfinished |
| `prior_incumbent`, `prior_party` | 2025–26 holder of the seat |
| `outcome` | `hold`, `flip_r_to_d`, `flip_d_to_r`, or `uncounted` |
| `incumbent_defeated` | `true` where MultiState notes the incumbent lost |
| `unopposed`, `other_candidates` | Whether there was no opponent, or who else ran |
| `result_status`, `as_of`, `source`, `note` | Status, date, provenance and context |
| `leadership_caucus`, `leadership_role` | 2027–28 leadership post the winner holds, if any (see below) |
| `leadership_status` | `Announced`, `Expected`, `Contested` or `Not announced` |
| `leadership_source`, `leadership_source_date`, `leadership_note` | Where the leadership entry comes from, and when |

## 2027–28 leadership (added 2026-11-22, as of 2026-11-19)

21 winners carry the `leadership_*` fields. A leader gets them only when both the name and the seat match: the leader's district comes from the 2025–26 roster, and that district's 2026 winner must agree on surname and first initial.

Every other post is in the separate [`legislature-leadership-2027-28`](../legislature-leadership-2027-28/) sheet, rather than being added here as a winner. That covers five Senate leaders whose odd-numbered seats were not on the 2026 ballot (Costa, Hughes, Pittman, Langerholc, Martin) and eight posts with no holder yet.

`Expected` and `Not announced` mean different things and are kept apart. An unresolved post has a blank holder, not a guess.

**Open items:**
- **Senate Democratic Caucus Chair** is unresolved (Pisciottano, Street and Boscola were contesting).
- **Senate Democratic Majority Whip:** Spotlight PA has Santarsiero, but earlier reporting by Stephen Caruso called it contested with Tartaglione. It stays `Expected` until a second source confirms.
- **January floor votes** decide Speaker (McClinton) and President Pro Tempore (Costa), both `Expected` until then.
- **Spotlight PA entries** carry 2026-11-19, the date of the briefing they were compiled from, not the articles' publication dates.
- **Philadelphia delegation officers** (Waxman, Bellmon, Green, Parker): the brief gave no status. They are recorded as `Announced` because PoliticsPA reported them as the delegation's officers.

## What it shows

| | Democratic | Republican | Not yet called |
|---|---|---|---|
| House (203 seats) | 114 | 89 | 0 |
| Senate, of the 25 seats up | 16 | 9 | 0 |

- **18 seats changed party, and 17 incumbents lost.** MultiState's own summary (15 and 14) predates the last three House calls. Sixteen flipped R to D: House HD-13, 18, 41, 44, 88 (open seat), 131, 137, 142, 143, 147, 160 and 187, and Senate SD-6, 16, 24 and 40. Two flipped D to R: HD-12 (Scott Timko over Brandon Dukes) and SD-36 (Tom Jones over James Malone).
- **The House goes from 103-100 to 114-89.** The Senate goes from 27-23 Republican to 26-24 Democratic, counting the 10 Democratic seats not on the ballot.
- **63 races were unopposed,** about three in four of them Democratic, per MultiState.

## Known gaps and caveats

- **Unofficial.** No seat here is certified yet. HD-41, 143 and 147 come from palegis's 2027–28 roster (checked 2026-12-01), not from vote counts, so those three records have no totals. On 2026-11-10 MultiState had HD-41's Republican incumbent trailing by a few dozen votes and the other two narrowly trailing.
- **Senate seats not on the ballot** have no record here. Their holders are in the 2025–26 roster.
- **Names are as MultiState writes them** (for example, "Bryan F Allen Jr"), and may differ from palegis.us.
- **HD-12 flipped back** in a rematch of the August 2026 special election that Dukes won by fewer than 100 votes. Dukes is in the 2025–26 roster as of 2026-10-05.
- **This replaces the earlier flips-only dataset.** That one, from the Nov 4 morning brief, had 6 House flips and 7 uncalled races; counting has since resolved four of the seven as flips (HD-12, 13, 131, 187).
- **Our two internal documents:** the Nov 4 election brief's "about 108 House Democrats" was a morning-after projection; the 111 in the transportation prioritization memo matches these results.

## License

CC BY 4.0. Please credit Transit Forward Philly and MultiState.
