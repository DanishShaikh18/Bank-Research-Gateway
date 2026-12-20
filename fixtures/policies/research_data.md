# Research data handling

Fictional policy RES-301. Effective 2026-03-01. Applies to staff preparing data for internal research or publication.

## Internal record linkage

When analysts need to link observations from separate systems, request project-specific tokens from the data steward under STAFF-SEC-015. Use the same project namespace for each approved input. Only the steward may access the mapping.

## Approval for a new research purpose

A new research purpose requires a new approval and a separate token namespace. Analysts must not join projects through dates of birth, postcodes or other indirect identifiers when a shared key is unavailable.

## Aggregate publication review

Before publishing a table, count distinct customers in each cell. Suppress any cell representing fewer than 10 customers, even when the table contains many more transactions. A customer making repeated payments counts once within the cell. Treat missing demographic information as a separate category rather than dropping it from the review.

Check whether a reader could reconstruct a hidden value by subtracting the visible cells from a row or column total. If so, suppress an additional cell or remove the revealing total. Repeat this check across all linked tables in the release. Changing the order of columns does not prevent reconstruction.

Compare the proposed release with the most recent published figures for the same population. A small change between reporting periods can identify a single new customer even when both totals pass the minimum count. Where this occurs, combine periods or broaden the reporting region before submitting the table again.

The minimum count alone does not authorize publication. The data steward must sign off on the final table, including the proposed captions and downloadable spreadsheet. Approval of a static chart does not cover an interactive dashboard that lets readers filter the underlying population. Each permitted filter combination must pass the same disclosure checks before the dashboard can be released.

When a reporting error is discovered after publication, withdraw the affected download and notify the data steward. Keep the original release in the restricted review workspace. A replacement table requires a fresh review against the withdrawn figures because readers may have saved them. This requirement applies even if the correction changes only one cell. The only exception is a spelling correction in a caption that changes neither the population definition nor the meaning of a measure. Record that correction in the release history without repeating the numerical checks.

## External tools

Do not upload row-level research extracts to external analysis tools. Replacing names with tokens does not make an extract suitable for public AI services. Only approved published aggregates may be used as public research inputs.
