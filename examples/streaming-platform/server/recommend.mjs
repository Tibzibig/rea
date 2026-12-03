// Recommendations from the profile's own signals. Each genre gets an affinity
// score from ratings (love > up > down), My List and viewing history; titles
// are ranked by affinity plus a little popularity, excluding anything the
// profile has already rated, saved or watched.

const RATING_WEIGHT = { love: 3, up: 2, down: -3 };

export function recommend(db, profile, titles) {
  const byId = new Map(titles.map((t) => [t.id, t]));
  const affinity = new Map();
  const bump = (titleId, weight) => {
    for (const g of byId.get(titleId)?.genres ?? []) {
      affinity.set(g, (affinity.get(g) ?? 0) + weight);
    }
  };
  const ratings = db
    .prepare("SELECT title_id, value FROM ratings WHERE profile_id = ?")
    .all(profile.id);
  for (const r of ratings) bump(r.title_id, RATING_WEIGHT[r.value]);
  const listed = db
    .prepare("SELECT title_id FROM my_list WHERE profile_id = ?")
    .all(profile.id);
  for (const r of listed) bump(r.title_id, 1);
  const watched = db
    .prepare(
      "SELECT title_id, COUNT(*) AS n FROM history WHERE profile_id = ? GROUP BY title_id",
    )
    .all(profile.id);
  for (const r of watched) bump(r.title_id, Math.min(3, r.n));

  // Already rated, saved or watched titles are known to the viewer.
  const exclude = new Set([
    ...ratings.map((r) => r.title_id),
    ...listed.map((r) => r.title_id),
    ...watched.map((r) => r.title_id),
  ]);
  const scored = titles
    .filter((t) => !exclude.has(t.id))
    .map((t) => ({
      id: t.id,
      score:
        t.genres.reduce((s, g) => s + (affinity.get(g) ?? 0), 0) + t.popularity,
    }))
    .sort((a, b) => b.score - a.score);

  // "Because you liked X": the most recent positive signal with similar titles.
  const seed =
    ratings.find((r) => r.value !== "down")?.title_id ??
    db
      .prepare(
        "SELECT title_id FROM history WHERE profile_id = ? ORDER BY watched_at DESC LIMIT 1",
      )
      .get(profile.id)?.title_id;
  let because = null;
  if (seed && byId.has(seed)) {
    const source = byId.get(seed);
    because = {
      titleId: seed,
      titles: titles
        .filter(
          (t) =>
            t.id !== seed && t.genres.some((g) => source.genres.includes(g)),
        )
        .sort((a, b) => b.popularity - a.popularity)
        .slice(0, 14)
        .map((t) => t.id),
    };
  }
  const topGenres = [...affinity.entries()]
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([g]) => g);
  return {
    forYou: scored.slice(0, 18).map((s) => s.id),
    because,
    topGenres,
    personalized: affinity.size > 0,
  };
}
