"""The single data pull: top up daily candles for every ticker any tool has used in the last 30 days."""
from hub import feed

if __name__ == "__main__":
    feed.install()
    feed.tidy()
    want = [t for (t,) in feed._sql("SELECT t FROM bars WHERE fetched > 0 ORDER BY t")]
    ok = feed.ensure(want, max_age=600)
    size = sum(f.stat().st_size for f in feed.STORE.rglob("*") if f.is_file()) / 1e6
    print(f"[pull] {len(want)} tickers held, {len(ok)} refreshed now, store {size:.0f} MB, {feed.STATS}")
