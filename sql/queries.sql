-- 10 quality questions for wafer.db (SQLite).
-- Open wafer.db with any SQLite tool, or run:  .venv\Scripts\python.exe scripts\run_queries.py
-- "Answer" is what the model says. "Label" is what an expert wrote in the dataset.
-- test_answers is a view: a saved question that you can use like a table. It has one row for each wafer of the test.
-- The table lots has one row for each lot of the test. All its wafers count there, also the ones without a label.

-- 1. Pareto: which defect patterns are most common, and how much do they add up to?
SELECT answer AS pattern,
       COUNT(*) AS wafers,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_percent,
       ROUND(100.0 * SUM(COUNT(*)) OVER (ORDER BY COUNT(*) DESC, answer) / SUM(COUNT(*)) OVER (), 1) AS added_up_percent
FROM test_answers
WHERE answer <> 'none'
GROUP BY answer
ORDER BY wafers DESC;

-- 2. How many lots have too many defects? Lots above the limit of the p-chart, counted for each pattern.
-- The limit is: average + 3 * square root of (average * (1 - average) / wafers in the lot). Only lots with 10 or more wafers.
-- repeat_of: some lots hold the same wafers as another lot. They count only once.
WITH big AS (SELECT * FROM lots WHERE wafers >= 10 AND repeat_of IS NULL),
     a AS (SELECT 1.0 * SUM(defects) / SUM(wafers) AS average FROM big)
SELECT d.name AS most_common_pattern,
       COUNT(*) AS lots_above_the_limit,
       SUM(b.defects = b.wafers) AS lots_where_every_wafer_has_a_defect,
       SUM(b.defects) AS defect_wafers
FROM big b
JOIN a
JOIN defect_types d ON d.defect_id = b.top_type_id
WHERE 1.0 * b.defects / b.wafers > a.average + 3 * SQRT(a.average * (1 - a.average) / b.wafers) OR b.defects = b.wafers
GROUP BY d.name
ORDER BY lots_above_the_limit DESC;

-- 3. Work list for a person: the wafers where the model is least sure.
SELECT wafer_id, lot, place, answer, ROUND(confidence, 3) AS confidence
FROM test_answers
WHERE needs_check = 1
ORDER BY confidence
LIMIT 20;

-- 4. Which patterns does the model mix up most often?
SELECT label, answer, COUNT(*) AS wafers
FROM test_answers
WHERE is_right = 0
GROUP BY label, answer
ORDER BY wafers DESC
LIMIT 15;

-- 5. Yield: how many dies are good for each labelled pattern? (All parts of the dataset.)
SELECT t.name AS label,
       COUNT(*) AS wafers,
       ROUND(100.0 - 100.0 * SUM(w.failed_dies) / SUM(w.dies), 1) AS die_yield_percent
FROM wafers w
JOIN defect_types t ON t.defect_id = w.label_id
GROUP BY t.name
ORDER BY die_yield_percent;

-- 6. Is the model still right when it is very sure? One row for each step of confidence.
SELECT CAST(MIN(confidence, 0.9999) * 10 AS INTEGER) * 10 AS confidence_from_percent,
       COUNT(*) AS wafers,
       ROUND(100.0 * AVG(is_right), 1) AS right_percent
FROM test_answers
GROUP BY confidence_from_percent
ORDER BY confidence_from_percent DESC;

-- 7. Final model against the simple baseline on the same test wafers.
SELECT r.name AS model,
       COUNT(*) AS wafers,
       ROUND(100.0 * AVG(p.is_right), 2) AS accuracy_percent,
       ROUND(100.0 * AVG(CASE WHEN t.name <> 'none' THEN p.is_right END), 2) AS right_on_defect_wafers_percent
FROM predictions p
JOIN model_runs r ON r.run_id = p.run_id
JOIN wafers w ON w.wafer_id = p.wafer_id AND w.split = 'test'
JOIN defect_types t ON t.defect_id = w.label_id
GROUP BY r.run_id
ORDER BY accuracy_percent DESC;

-- 8. In which lots do the same die places fail on most wafers? This can point to one shared problem.
-- "By luck" is the number of places to expect if the failed dies of every wafer were at random places.
SELECT l.lot, d.name AS most_common_pattern, l.wafers, l.defects, l.same_places, ROUND(l.same_places_by_luck, 1) AS same_places_by_luck
FROM lots l
JOIN defect_types d ON d.defect_id = l.top_type_id
WHERE l.wafers >= 10 AND l.repeat_of IS NULL
ORDER BY l.same_places - l.same_places_by_luck DESC
LIMIT 15;

-- 9. In which lots do the defects start or stop at one wafer? Ask what changed there: tool, chamber, recipe or cassette.
SELECT l.lot, d.name AS most_common_pattern, l.change_after AS after_place,
       l.before_defects || ' of ' || l.before_wafers AS defects_before,
       l.after_defects || ' of ' || l.after_wafers AS defects_after
FROM lots l
JOIN defect_types d ON d.defect_id = l.top_type_id
WHERE l.change_after IS NOT NULL AND l.repeat_of IS NULL
ORDER BY ABS(1.0 * l.before_defects / l.before_wafers - 1.0 * l.after_defects / l.after_wafers) DESC;

-- 10. Which defects does the model miss, and who sees them? Missed means: the label is a defect, the answer is "none".
SELECT label,
       COUNT(*) AS wafers,
       SUM(answer = 'none') AS missed,
       SUM(answer = 'none' AND needs_check = 1) AS a_person_checks_them,
       SUM(answer = 'none' AND needs_check = 0) AS nobody_checks_them
FROM test_answers
WHERE label <> 'none'
GROUP BY label
ORDER BY nobody_checks_them DESC;
