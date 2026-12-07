# Philadelphia City Council members

**One-line summary:** The ten district Councilmembers and seven at-large members, with no party, titles or votes, so it can sit next to nonpartisan district data.

## Source

- **Original source:** [Philadelphia City Council, Council Members](https://phlcouncil.com/councilmembers/)
- **Pulled on:** 2026-12-01
- **Geography:** City of Philadelphia
- **Time period covered:** The roster as the Council's website lists it on the pull date

## Processing

Names were copied as the page prints them. Leadership titles, which the page lists, were left out because they change and are not needed for district data. A second copy kept by Build Philly Now matched the page name for name.

## Files

| File | Format | Description |
|---|---|---|
| `council-members.csv` | CSV | 17 rows: 10 district seats and 7 at-large seats |

## Columns

| Column | Type | Description |
|---|---|---|
| `seat` | text | `District` or `At-large` |
| `district` | number | Council district 1 to 10. Blank for at-large seats |
| `name` | text | As printed by the Council |

## Known gaps and caveats

- The Council's page does not date its roster, so check it before publishing anything that names a member. The next regular election is 2027.
- Council districts are the 2024 map used in [`septa-accelerate-station-service`](../../septa-region/septa-accelerate-station-service/).

## License

CC BY 4.0. Please credit Transit Forward Philly and the Philadelphia City Council.
