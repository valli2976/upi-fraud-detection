-- PostgreSQL queries on the application database.

-- Flag rate by hour of day
SELECT hour, COUNT(*) AS txns,
       ROUND(100.0 * COUNT(*) FILTER (WHERE risk = 'High') / COUNT(*), 2) AS flagged_pct
FROM transactions GROUP BY hour ORDER BY hour;

-- Users with the most High-risk transactions
SELECT user_id, COUNT(*) AS flagged, SUM(amount) AS total_amount
FROM transactions WHERE risk = 'High'
GROUP BY user_id ORDER BY flagged DESC LIMIT 10;
