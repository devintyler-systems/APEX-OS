"""
scripts/seed_draft_results_r3_r7_2026.py — seed draft_results with 2026 picks 64-257.

draft_results held picks 1-63 (migration 0061 seed). Pick 64 (last of Round 2) and all of
Rounds 3-7 were missing, so the post-draft audit could only grade the first 63 picks.

Source
------
English Wikipedia "2026 NFL draft", raw wikitext, fetched 2026-12-16; the page states its
selections follow the NFL's official draft tracker. Each {{NFLDraft-row}} template was parsed
deterministically (257 rows, picks 1-257, no gaps). sha256 of the wikitext:
  eef49bede5ac56c7b37af1f1aa4a8787f851513db57409a518de6bd95f12218b
Picks 1-63 of that source agree with the existing draft_results rows on team and player
(Vega Ioane / Olaivavega Ioane is the same player).

Matching
--------
Each pick carries the prospect_id resolved at authoring time by name_key against active
season-1 prospects (all 189 matched picks had exactly one active candidate; 15 school strings
differ only by abbreviation, e.g. TCU / Texas Christian). At run time every embedded PID must
still be active and have the same name_key, otherwise the script refuses.
5 picks have no prospect row at all (prospect_id None) and are SKIPPED, not invented:
  203 CJ Williams (WR, Stanford), 233 Zach Durfee (DE, Washington),
  240 Parker Hughes (LB, Middle Tennessee), 251 Uar Bernard (DT, IPP),
  255 Michael Dansby (CB, Arizona).

What is written
---------------
INSERT OR IGNORE into draft_results (UNIQUE season_id+pick_overall and prospect_id+season_id).
The at-draft snapshot columns (apex_score_at_draft, apex_tier_at_draft, consensus_rank_at_draft,
divergence_at_draft) are left NULL on purpose: the R1-R2 values were mostly written after Round 1
began, so they are not a trustworthy snapshot. The audit reads pre-R1 values from
v_draft_audit_2026 (migration 0062_predraft_baseline_2026). notes records the source.
No existing draft_results row is modified. Backup before write; one transaction; idempotent.

Usage
-----
  python -m scripts.seed_draft_results_r3_r7_2026 --apply 0   # dry run
  python -m scripts.seed_draft_results_r3_r7_2026 --apply 1   # write
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from draftos.config import PATHS
from draftos.normalize.names import name_norm_and_key

SEASON_ID = 1
SOURCE_NOTE = ("seed S126: en.wikipedia 2026 NFL draft wikitext (NFL draft tracker), "
               "sha256 eef49bed; at-draft snapshot NULL by design - see v_draft_audit_2026")

TEAM_ABBREV = {
    "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL",
    "Buffalo Bills": "BUF", "Carolina Panthers": "CAR", "Chicago Bears": "CHI",
    "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE", "Dallas Cowboys": "DAL",
    "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
    "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX",
    "Kansas City Chiefs": "KC", "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC",
    "Los Angeles Rams": "LAR", "Miami Dolphins": "MIA", "Minnesota Vikings": "MIN",
    "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
    "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT",
    "San Francisco 49ers": "SF", "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB",
    "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
}

# (pick_overall, round, pick_in_round, prospect_id | None, player, position, college, team)
PICKS = [
    (64, 2, 32, 3590, 'Bud Clark', 'S', 'TCU', 'Seattle Seahawks'),
    (65, 3, 1, 138, 'Carson Beck', 'QB', 'Miami (FL)', 'Arizona Cardinals'),
    (66, 3, 2, 257, 'Tyler Onyedim', 'DT', 'Texas A&M', 'Denver Broncos'),
    (67, 3, 3, 116, 'Keyron Crawford', 'DE', 'Auburn', 'Las Vegas Raiders'),
    (68, 3, 4, 137, 'Markel Bell', 'T', 'Miami (FL)', 'Philadelphia Eagles'),
    (69, 3, 5, 3822, 'Sam Roush', 'TE', 'Stanford', 'Chicago Bears'),
    (70, 3, 6, 43, 'Romello Height', 'OLB', 'Texas Tech', 'San Francisco 49ers'),
    (71, 3, 7, 63, 'Antonio Williams', 'WR', 'Clemson', 'Washington Commanders'),
    (72, 3, 8, 159, 'Tacario Davis', 'CB', 'Washington', 'Cincinnati Bengals'),
    (73, 3, 9, 151, 'Oscar Delp', 'TE', 'Georgia', 'New Orleans Saints'),
    (74, 3, 10, 70, 'Malachi Fields', 'WR', 'Notre Dame', 'New York Giants'),
    (75, 3, 11, 197, 'Caleb Douglas', 'WR', 'Texas Tech', 'Miami Dolphins'),
    (76, 3, 12, 3676, 'Drew Allar', 'QB', 'Penn State', 'Pittsburgh Steelers'),
    (77, 3, 13, 161, 'Chris McClellan', 'DT', 'Missouri', 'Green Bay Packers'),
    (78, 3, 14, 15, 'A. J. Haulcy', 'S', 'LSU', 'Indianapolis Colts'),
    (79, 3, 15, 32, 'Zachariah Branch', 'WR', 'Georgia', 'Atlanta Falcons'),
    (80, 3, 16, 3643, "Ja'Kobi Lane", 'WR', 'USC', 'Baltimore Ravens'),
    (81, 3, 17, 344, 'Albert Regis', 'DT', 'Texas A&M', 'Jacksonville Jaguars'),
    (82, 3, 18, 110, 'Domonique Orange', 'DT', 'Iowa State', 'Minnesota Vikings'),
    (83, 3, 19, 65, 'Chris Brazzell II', 'WR', 'Tennessee', 'Carolina Panthers'),
    (84, 3, 20, 3982, 'Ted Hurst', 'WR', 'Georgia State', 'Tampa Bay Buccaneers'),
    (85, 3, 21, 107, 'Daylen Everette', 'CB', 'Georgia', 'Pittsburgh Steelers'),
    (86, 3, 22, 53, 'Austin Barber', 'T', 'Florida', 'Cleveland Browns'),
    (87, 3, 23, 3813, 'Will Kacmarek', 'TE', 'Ohio State', 'Miami Dolphins'),
    (88, 3, 24, 55, 'Emmanuel Pregnon', 'G', 'Oregon', 'Jacksonville Jaguars'),
    (89, 3, 25, 333, 'Zavion Thomas', 'WR', 'LSU', 'Chicago Bears'),
    (90, 3, 26, 142, 'Kaelon Black', 'RB', 'Indiana', 'San Francisco 49ers'),
    (91, 3, 27, 3802, 'Trey Zuhn III', 'C', 'Texas A&M', 'Las Vegas Raiders'),
    (92, 3, 28, 372, 'Jaishawn Barham', 'OLB', 'Michigan', 'Dallas Cowboys'),
    (93, 3, 29, 187, 'Keagen Trost', 'T', 'Missouri', 'Los Angeles Rams'),
    (94, 3, 30, 64, 'Chris Bell', 'WR', 'Louisville', 'Miami Dolphins'),
    (95, 3, 31, 3675, 'Eli Raridon', 'TE', 'Notre Dame', 'New England Patriots'),
    (96, 3, 32, 56, 'Gennings Dunker', 'T', 'Iowa', 'Pittsburgh Steelers'),
    (97, 3, 33, 97, 'Caleb Tiernan', 'T', 'Northwestern', 'Minnesota Vikings'),
    (98, 3, 34, 238, 'Jakobe Thomas', 'S', 'Miami (FL)', 'Minnesota Vikings'),
    (99, 3, 35, 109, 'Julian Neal', 'CB', 'Arkansas', 'Seattle Seahawks'),
    (100, 3, 36, 1581, 'Jalen Huskey', 'S', 'Maryland', 'Jacksonville Jaguars'),
    (101, 4, 1, 38, 'Jermod McCoy', 'CB', 'Tennessee', 'Las Vegas Raiders'),
    (102, 4, 2, 3709, 'Jude Bowry', 'T', 'Boston College', 'Buffalo Bills'),
    (103, 4, 3, 77, 'Darrell Jackson Jr.', 'DT', 'Florida State', 'New York Jets'),
    (104, 4, 4, 348, 'Kaleb Proctor', 'DT', 'Southeastern Louisiana', 'Arizona Cardinals'),
    (105, 4, 5, 103, 'Brenen Thompson', 'WR', 'Mississippi State', 'Los Angeles Chargers'),
    (106, 4, 6, 404, 'Febechi Nwaiwu', 'G', 'Oklahoma', 'Houston Texans'),
    (107, 4, 7, 164, 'Gracen Halton', 'DT', 'Oklahoma', 'San Francisco 49ers'),
    (108, 4, 8, 141, 'Jonah Coleman', 'RB', 'Washington', 'Denver Broncos'),
    (109, 4, 9, 252, 'Jadon Canady', 'CB', 'Oregon', 'Kansas City Chiefs'),
    (110, 4, 10, 3569, 'Cade Klubnik', 'QB', 'Clemson', 'New York Jets'),
    (111, 4, 11, 3967, 'Kage Casey', 'T', 'Boise State', 'Denver Broncos'),
    (112, 4, 12, 3706, 'Drew Shelton', 'T', 'Penn State', 'Dallas Cowboys'),
    (113, 4, 13, 135, 'Jalen Farmer', 'G', 'Kentucky', 'Indianapolis Colts'),
    (114, 4, 14, 37, 'Devin Moore', 'CB', 'Florida', 'Dallas Cowboys'),
    (115, 4, 15, 67, 'Elijah Sarratt', 'WR', 'Indiana', 'Baltimore Ravens'),
    (116, 4, 16, 338, 'Keionte Scott', 'CB', 'Miami (FL)', 'Tampa Bay Buccaneers'),
    (117, 4, 17, 692, 'Travis Burke', 'T', 'Memphis', 'Los Angeles Chargers'),
    (118, 4, 18, 375, 'Jimmy Rolder', 'LB', 'Michigan', 'Detroit Lions'),
    (119, 4, 19, 260, 'Wesley Williams', 'DE', 'Duke', 'Jacksonville Jaguars'),
    (120, 4, 20, 3668, 'Dani Dennis-Sutton', 'DE', 'Penn State', 'Green Bay Packers'),
    (121, 4, 21, 330, 'Kaden Wetjen', 'WR', 'Iowa', 'Pittsburgh Steelers'),
    (122, 4, 22, 3580, 'Mike Washington Jr.', 'RB', 'Arkansas', 'Las Vegas Raiders'),
    (123, 4, 23, 3859, 'Wade Woodaz', 'LB', 'Clemson', 'Houston Texans'),
    (124, 4, 24, 13, 'Malik Muhammad', 'CB', 'Texas', 'Chicago Bears'),
    (125, 4, 25, 200, 'Skyler Bell', 'WR', 'UConn', 'Buffalo Bills'),
    (126, 4, 26, 3379, 'Kaleb Elarms-Orr', 'LB', 'TCU', 'Buffalo Bills'),
    (127, 4, 27, 401, 'Carver Willis', 'T', 'Washington', 'San Francisco 49ers'),
    (128, 4, 28, 225, 'Connor Lew', 'C', 'Auburn', 'Cincinnati Bengals'),
    (129, 4, 29, 3593, 'Will Lee III', 'CB', 'Texas A&M', 'Carolina Panthers'),
    (130, 4, 30, 3818, 'Trey Moore', 'DE', 'Texas', 'Miami Dolphins'),
    (131, 4, 31, 147, 'Genesis Smith', 'S', 'Arizona', 'Los Angeles Chargers'),
    (132, 4, 32, 227, 'Jeremiah Wright', 'G', 'Auburn', 'New Orleans Saints'),
    (133, 4, 33, 876, 'Matthew Hibner', 'TE', 'SMU', 'Baltimore Ravens'),
    (134, 4, 34, 1468, 'Kendal Daniels', 'LB', 'Oklahoma', 'Atlanta Falcons'),
    (135, 4, 35, 171, 'Bryce Boettcher', 'LB', 'Oregon', 'Indianapolis Colts'),
    (136, 4, 36, 153, 'Bryce Lance', 'WR', 'North Dakota State', 'New Orleans Saints'),
    (137, 4, 37, 24, 'LT Overton', 'DT', 'Alabama', 'Dallas Cowboys'),
    (138, 4, 38, 48, 'Kyle Louis', 'LB', 'Pittsburgh', 'Miami Dolphins'),
    (139, 4, 39, 203, 'Ephesians Prysock', 'CB', 'Washington', 'San Francisco 49ers'),
    (140, 4, 40, 323, 'Colbie Young', 'WR', 'Georgia', 'Cincinnati Bengals'),
    (141, 5, 1, 148, 'Kamari Ramsey', 'S', 'USC', 'Houston Texans'),
    (142, 5, 2, 186, 'Fernando Carmona', 'G', 'Arkansas', 'Tennessee Titans'),
    (143, 5, 3, 156, 'Reggie Virgil', 'WR', 'Texas Tech', 'Arizona Cardinals'),
    (144, 5, 4, 3823, 'Sam Hecht', 'C', 'Kansas State', 'Carolina Panthers'),
    (145, 5, 5, 3629, 'Nick Barrett', 'DT', 'South Carolina', 'Los Angeles Chargers'),
    (146, 5, 6, 408, 'Parker Brailsford', 'C', 'Alabama', 'Cleveland Browns'),
    (147, 5, 7, 114, 'Joshua Josephs', 'DE', 'Tennessee', 'Washington Commanders'),
    (148, 5, 8, 3584, 'Beau Stephens', 'G', 'Iowa', 'Seattle Seahawks'),
    (149, 5, 9, 272, 'Justin Jefferson', 'LB', 'Alabama', 'Cleveland Browns'),
    (150, 5, 10, 421, 'Dalton Johnson', 'S', 'Arizona', 'Las Vegas Raiders'),
    (151, 5, 11, 100, 'Zakee Wheatley', 'S', 'Penn State', 'Carolina Panthers'),
    (152, 5, 12, 101, 'Justin Joly', 'TE', 'NC State', 'Denver Broncos'),
    (153, 5, 13, 406, 'Jager Burton', 'C', 'Kentucky', 'Green Bay Packers'),
    (154, 5, 14, 1199, 'Jaden Dugger', 'LB', 'Louisiana', 'San Francisco 49ers'),
    (155, 5, 15, 162, 'DeMonte Capehart', 'DT', 'Clemson', 'Tampa Bay Buccaneers'),
    (156, 5, 16, 463, 'George Gumbs Jr.', 'DE', 'Florida', 'Indianapolis Colts'),
    (157, 5, 17, 74, 'Keith Abney II', 'CB', 'Arizona State', 'Detroit Lions'),
    (158, 5, 18, 310, 'Michael Taaffe', 'S', 'Texas', 'Miami Dolphins'),
    (159, 5, 19, 386, 'Max Bredeson', 'FB', 'Michigan', 'Minnesota Vikings'),
    (160, 5, 20, 183, 'Billy Schrauth', 'G', 'Notre Dame', 'Tampa Bay Buccaneers'),
    (161, 5, 21, 59, 'Emmett Johnson', 'RB', 'Nebraska', 'Kansas City Chiefs'),
    (162, 5, 22, 34, 'Chandler Rivers', 'CB', 'Duke', 'Baltimore Ravens'),
    (163, 5, 23, 106, 'Charles Demmings', 'CB', 'Stephen F. Austin', 'Minnesota Vikings'),
    (164, 5, 24, 152, 'Tanner Koziol', 'TE', 'Houston', 'Jacksonville Jaguars'),
    (165, 5, 25, 145, 'Nicholas Singleton', 'RB', 'Penn State', 'Tennessee Titans'),
    (166, 5, 26, 217, 'Keyshaun Elliott', 'LB', 'Arizona State', 'Chicago Bears'),
    (167, 5, 27, 309, 'Jalon Kilgore', 'S', 'South Carolina', 'Buffalo Bills'),
    (168, 5, 28, 198, 'Kendrick Law', 'WR', 'Kentucky', 'Detroit Lions'),
    (169, 5, 29, 431, 'Riley Nowakowski', 'TE', 'Indiana', 'Pittsburgh Steelers'),
    (170, 5, 30, 4286, 'Joe Royer', 'TE', 'Cincinnati', 'Cleveland Browns'),
    (171, 5, 31, 1596, 'Karon Prunty', 'CB', 'Wake Forest', 'New England Patriots'),
    (172, 5, 32, 1599, 'Lorenzo Styles Jr.', 'S', 'Ohio State', 'New Orleans Saints'),
    (173, 5, 33, 3644, 'Josh Cuevas', 'TE', 'Alabama', 'Baltimore Ravens'),
    (174, 5, 34, 3746, 'Adam Randall', 'RB', 'Clemson', 'Baltimore Ravens'),
    (175, 5, 35, 158, 'Hezekiah Masses', 'CB', 'California', 'Las Vegas Raiders'),
    (176, 5, 36, 324, 'Cyrus Allen', 'WR', 'Cincinnati', 'Kansas City Chiefs'),
    (177, 5, 37, 199, 'Kevin Coleman Jr.', 'WR', 'Missouri', 'Miami Dolphins'),
    (178, 5, 38, 3970, 'Cole Payton', 'QB', 'North Dakota State', 'Philadelphia Eagles'),
    (179, 5, 39, 403, 'Enrique Cruz Jr.', 'OT', 'Kansas', 'San Francisco 49ers'),
    (180, 5, 40, 1505, 'Seydou Traore', 'TE', 'Mississippi State', 'Miami Dolphins'),
    (181, 5, 41, 3684, 'Zane Durant', 'DT', 'Penn State', 'Buffalo Bills'),
    (182, 6, 1, 190, 'Taylen Green', 'QB', 'Arkansas', 'Cleveland Browns'),
    (183, 6, 2, 273, 'Karson Sharar', 'LB', 'Iowa', 'Arizona Cardinals'),
    (184, 6, 3, 1031, 'Jackie Marshall', 'DT', 'Baylor', 'Tennessee Titans'),
    (185, 6, 4, 426, 'Bauer Sharp', 'TE', 'LSU', 'Tampa Bay Buccaneers'),
    (186, 6, 5, 3206, 'Bobby Jamison-Travis', 'DT', 'Auburn', 'New York Giants'),
    (187, 6, 6, 143, 'Kaytron Allen', 'RB', 'Penn State', 'Washington Commanders'),
    (188, 6, 7, 4003, 'Anez Cooper', 'G', 'Miami (FL)', 'New York Jets'),
    (189, 6, 8, 184, 'Brian Parker II', 'C', 'Duke', 'Cincinnati Bengals'),
    (190, 6, 9, 196, 'Barion Brown', 'WR', 'LSU', 'New Orleans Saints'),
    (191, 6, 10, 3616, 'Josh Cameron', 'WR', 'Baylor', 'Jacksonville Jaguars'),
    (192, 6, 11, 125, 'J. C. Davis', 'OT', 'Illinois', 'New York Giants'),
    (193, 6, 12, 174, 'Jack Kelly', 'LB', 'BYU', 'New York Giants'),
    (194, 6, 13, 3814, 'Pat Coogan', 'C', 'Indiana', 'Tennessee Titans'),
    (195, 6, 14, 249, 'Malik Benson', 'WR', 'Oregon', 'Las Vegas Raiders'),
    (196, 6, 15, 133, 'Dametrious Crownover', 'OT', 'Texas A&M', 'New England Patriots'),
    (197, 6, 16, 120, 'CJ Daniels', 'WR', 'Miami (FL)', 'Los Angeles Rams'),
    (198, 6, 17, 191, 'Demond Claiborne', 'RB', 'Wake Forest', 'Minnesota Vikings'),
    (199, 6, 18, 925, 'Emmanuel Henderson', 'WR', 'Kansas', 'Seattle Seahawks'),
    (200, 6, 19, 121, 'DJ Campbell', 'G', 'Texas', 'Miami Dolphins'),
    (201, 6, 20, 108, 'Domani Jackson', 'CB', 'Alabama', 'Green Bay Packers'),
    (202, 6, 21, 288, 'Logan Taylor', 'G', 'Boston College', 'Los Angeles Chargers'),
    (203, 6, 22, None, 'CJ Williams', 'WR', 'Stanford', 'Jacksonville Jaguars'),
    (204, 6, 23, 439, 'Lewis Bond', 'WR', 'Boston College', 'Houston Texans'),
    (205, 6, 24, 3463, 'Skyler Gill-Howard', 'DT', 'Texas Tech', 'Detroit Lions'),
    (206, 6, 25, 3715, 'Alex Harkey', 'G', 'Oregon', 'Los Angeles Chargers'),
    (207, 6, 26, 289, 'Micah Morris', 'G', 'Georgia', 'Philadelphia Eagles'),
    (208, 6, 27, 3194, 'Anterio Thompson', 'DT', 'Washington', 'Atlanta Falcons'),
    (209, 6, 28, 3976, 'Matt Gulbin', 'C', 'Michigan State', 'Washington Commanders'),
    (210, 6, 29, 1652, 'Gabriel Rubio', 'DT', 'Notre Dame', 'Pittsburgh Steelers'),
    (211, 6, 30, 4019, 'Ryan Eckley', 'P', 'Michigan State', 'Baltimore Ravens'),
    (212, 6, 31, 387, 'Namdi Obiazor', 'LB', 'TCU', 'New England Patriots'),
    (213, 6, 32, 1039, 'Jordan van den Berg', 'DT', 'Georgia Tech', 'Chicago Bears'),
    (214, 6, 33, 113, 'Caden Curry', 'DE', 'Ohio State', 'Indianapolis Colts'),
    (215, 6, 34, 88, 'Harold Perkins Jr.', 'LB', 'LSU', 'Atlanta Falcons'),
    (216, 6, 35, 3864, 'Trey Smack', 'K', 'Florida', 'Green Bay Packers'),
    (217, 7, 1, 1393, 'Jayden Williams', 'OT', 'Ole Miss', 'Arizona Cardinals'),
    (218, 7, 2, 3076, 'Anthony Smith', 'WR', 'East Carolina', 'Dallas Cowboys'),
    (219, 7, 3, 131, 'TJ Hall', 'CB', 'Iowa', 'New Orleans Saints'),
    (220, 7, 4, 343, 'Toriano Pride Jr.', 'CB', 'Missouri', 'Buffalo Bills'),
    (221, 7, 5, 3683, 'Jack Endries', 'TE', 'Texas', 'Cincinnati Bengals'),
    (222, 7, 6, 3634, 'Tyre West', 'DE', 'Tennessee', 'Detroit Lions'),
    (223, 7, 7, 410, 'Athan Kaliakmanis', 'QB', 'Rutgers', 'Washington Commanders'),
    (224, 7, 8, 3450, 'Robert Spears-Jennings', 'S', 'Oklahoma', 'Pittsburgh Steelers'),
    (225, 7, 9, 867, 'Jaren Kanak', 'TE', 'Oklahoma', 'Tennessee Titans'),
    (226, 7, 10, 458, 'Landon Robinson', 'DT', 'Navy', 'Cincinnati Bengals'),
    (227, 7, 11, 3320, 'Jackson Kuwatch', 'LB', 'Miami (OH)', 'Carolina Panthers'),
    (228, 7, 12, 182, 'VJ Payne', 'S', 'Kansas State', 'New York Jets'),
    (229, 7, 13, 1703, 'Brandon Cleveland', 'DT', 'NC State', 'Las Vegas Raiders'),
    (230, 7, 14, 4032, 'Eli Heidenreich', 'RB', 'Navy', 'Pittsburgh Steelers'),
    (231, 7, 15, 679, 'Ethan Onianwa', 'OT', 'Ohio State', 'Atlanta Falcons'),
    (232, 7, 16, 3661, 'Tim Keenan III', 'DT', 'Alabama', 'Los Angeles Rams'),
    (233, 7, 17, None, 'Zach Durfee', 'DE', 'Washington', 'Jacksonville Jaguars'),
    (234, 7, 18, 188, 'Behren Morton', 'QB', 'Texas Tech', 'New England Patriots'),
    (235, 7, 19, 3292, 'Gavin Gerhardt', 'C', 'Cincinnati', 'Minnesota Vikings'),
    (236, 7, 20, 335, 'Andre Fuller', 'CB', 'Toledo', 'Seattle Seahawks'),
    (237, 7, 21, 3596, 'Seth McGowan', 'RB', 'Kentucky', 'Indianapolis Colts'),
    (238, 7, 22, 3641, 'Max Llewellyn', 'DE', 'Iowa', 'Miami Dolphins'),
    (239, 7, 23, 839, 'Tommy Doman', 'P', 'Florida', 'Buffalo Bills'),
    (240, 7, 24, None, 'Parker Hughes', 'LB', 'Middle Tennessee', 'Jacksonville Jaguars'),
    (241, 7, 25, 3196, "Ar'maj Reed-Adams", 'G', 'Texas A&M', 'Buffalo Bills'),
    (242, 7, 26, 255, 'Deven Eastern', 'DT', 'Minnesota', 'Seattle Seahawks'),
    (243, 7, 27, 83, 'Aiden Fisher', 'LB', 'Indiana', 'Houston Texans'),
    (244, 7, 28, 3650, 'Cole Wisniewski', 'S', 'Texas Tech', 'Philadelphia Eagles'),
    (245, 7, 29, 3873, 'Jam Miller', 'RB', 'Alabama', 'New England Patriots'),
    (246, 7, 30, 3002, 'Miles Scott', 'S', 'Illinois', 'Denver Broncos'),
    (247, 7, 31, 352, 'Quintayvious Hutchins', 'DE', 'Boston College', 'New England Patriots'),
    (248, 7, 32, 427, 'Carsen Ryan', 'TE', 'BYU', 'Cleveland Browns'),
    (249, 7, 33, 58, 'Garrett Nussmeier', 'QB', 'LSU', 'Kansas City Chiefs'),
    (250, 7, 34, 111, 'Rayshaun Benny', 'DT', 'Michigan', 'Baltimore Ravens'),
    (251, 7, 35, None, 'Uar Bernard', 'DT', '', 'Philadelphia Eagles'),
    (252, 7, 36, 3386, 'Keyshawn James-Newby', 'DE', 'New Mexico', 'Philadelphia Eagles'),
    (253, 7, 37, 3875, 'Evan Beerntsen', 'OG', 'Northwestern', 'Baltimore Ravens'),
    (254, 7, 38, 104, 'Deion Burks', 'WR', 'Oklahoma', 'Indianapolis Colts'),
    (255, 7, 39, None, 'Michael Dansby', 'CB', 'Arizona', 'Seattle Seahawks'),
    (256, 7, 40, 149, 'Dallen Bentley', 'TE', 'Utah', 'Denver Broncos'),
    (257, 7, 41, 3642, 'Red Murdock', 'LB', 'Buffalo', 'Denver Broncos'),
]


def _check(conn: sqlite3.Connection) -> tuple[list[tuple], list[tuple], list[str]]:
    """Return (rows_to_insert, skipped, problems). Read-only."""
    problems: list[str] = []
    overall = [p[0] for p in PICKS]
    if overall != list(range(64, 258)):
        problems.append("embedded pick list is not exactly picks 64-257")
    rows, skipped = [], []
    for po, rnd, pir, pid, player, pos, college, team in PICKS:
        if team not in TEAM_ABBREV:
            problems.append(f"pick {po}: unknown team {team!r}")
            continue
        if pid is None:
            skipped.append((po, player, pos, college, team))
            continue
        r = conn.execute("SELECT name_key, is_active, season_id FROM prospects WHERE prospect_id=?",
                         (pid,)).fetchone()
        _, key = name_norm_and_key(player)
        if r is None:
            problems.append(f"pick {po} {player}: pid {pid} not found")
        elif r[1] != 1 or r[2] != SEASON_ID:
            problems.append(f"pick {po} {player}: pid {pid} is no longer an active season-1 prospect")
        elif r[0] != key:
            problems.append(f"pick {po} {player}: pid {pid} name_key {r[0]!r} != {key!r}")
        else:
            rows.append((pid, SEASON_ID, po, rnd, pir, team, TEAM_ABBREV[team], SOURCE_NOTE))
    for po, pid in conn.execute("SELECT pick_overall, prospect_id FROM draft_results WHERE season_id=? "
                                "AND pick_overall >= 64", (SEASON_ID,)):
        want = next((r[0] for r in rows if r[2] == po), None)
        if want is not None and want != pid:
            problems.append(f"pick {po}: draft_results already holds pid {pid}, source says {want}")
    taken = {pid: po for pid, po in conn.execute(
        "SELECT prospect_id, pick_overall FROM draft_results WHERE season_id=?", (SEASON_ID,))}
    for r in rows:
        if r[0] in taken and taken[r[0]] != r[2]:
            problems.append(f"pid {r[0]} already recorded at pick {taken[r[0]]}, source says {r[2]}")
    return rows, skipped, problems


def _backup(db: Path) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dst = db.parent.parent / "exports" / "backups" / f"draftos.sqlite.backup.seed_r3_r7_{ts}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(db, dst)
    return dst


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--db", type=Path, default=PATHS.db)
    args = ap.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        rows, skipped, problems = _check(conn)
        have = {r[0] for r in conn.execute("SELECT pick_overall FROM draft_results WHERE season_id=?",
                                           (SEASON_ID,))}
        new = [r for r in rows if r[2] not in have]
        print(f"Target DB : {args.db}")
        print(f"Mode      : {'APPLY' if args.apply else 'DRY RUN'}")
        print(f"Source picks 64-257 : {len(PICKS)}  matched {len(rows)}  skipped (no prospect) {len(skipped)}")
        print(f"Already in draft_results: {len(rows) - len(new)}   to insert: {len(new)}")
        by_round: dict[int, int] = {}
        for r in new:
            by_round[r[3]] = by_round.get(r[3], 0) + 1
        print("To insert by round:", ", ".join(f"R{k} {v}" for k, v in sorted(by_round.items())) or "none")
        for s in skipped:
            print(f"  SKIP pick {s[0]:>3}  {s[1]} ({s[2]}, {s[3] or 'no college'}) - {s[4]}: no prospect row")
        if problems:
            print("REFUSED:")
            for p in problems:
                print("  " + p)
            return 2
        if not args.apply:
            print("\n[DRY RUN] No changes written. Re-run with --apply 1.")
            return 0
        if not new:
            print("Nothing to insert.")
            return 0
        conn.close()
        print(f"Backup    : {_backup(args.db)}")
        conn = sqlite3.connect(args.db)
        with conn:
            cur = conn.executemany(
                "INSERT OR IGNORE INTO draft_results (prospect_id, season_id, pick_overall, pick_round, "
                "pick_in_round, team_name, team_abbrev, notes) VALUES (?,?,?,?,?,?,?,?)", new)
        n = conn.execute("SELECT COUNT(*) FROM draft_results WHERE season_id=?", (SEASON_ID,)).fetchone()[0]
        print(f"Inserted  : {cur.rowcount} rows; draft_results now holds {n} picks")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
