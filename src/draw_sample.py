"""Recreate the locked stratified main sample and disjoint pilot from the frame."""
from .common import ROOT, config, manifest_update, read_csv, read_json, sha256_file, stable_rank, write_csv, write_json

SAMPLE_FIELDS = ["record_id", "file_sha", "stratum", "population_size", "sample_size", "inclusion_probability", "design_weight", "random_rank"]


def select_sample(frame, cfg):
    seed = cfg["seed"]
    sample, pilot = [], []
    for h in ["singleton", "reused"]:
        population = [r for r in frame if (int(r["n_repos"]) == 1) == (h == "singleton")]
        ranked = sorted(population, key=lambda r: stable_rank(seed, "main-" + h, r["file_sha"]))
        n, N = min(cfg["main_per_stratum"], len(ranked)), len(ranked)
        for rank, r in enumerate(ranked[:n], 1):
            sample.append(dict(record_id=r["record_id"], file_sha=r["file_sha"], stratum=h, population_size=N, sample_size=n, inclusion_probability=n / N, design_weight=N / n, random_rank=rank))
    main_ids = {r["record_id"] for r in sample}
    remaining = [r for r in frame if r["record_id"] not in main_ids]
    # Length-stratified pilot covers short and long documents without opening main texts.
    remaining.sort(key=lambda r: (int(r["text_chars"]), r["file_sha"]))
    buckets = [remaining[i * len(remaining) // 4:(i + 1) * len(remaining) // 4] for i in range(4)]
    quota = cfg["pilot_size"] // 4
    for i, bucket in enumerate(buckets):
        k = quota + int(i < cfg["pilot_size"] % 4)
        pilot.extend(sorted(bucket, key=lambda r: stable_rank(seed, f"pilot-{i}", r["file_sha"]))[:k])
    return sorted(sample, key=lambda r: r["record_id"]), sorted(pilot, key=lambda r: r["record_id"])


def draw_sample():
    cfg=config()
    frame=read_csv(ROOT/"data/cleaned_contents.csv")
    sample,pilot=select_sample(frame,cfg)
    identity=dict(seed=cfg["seed"],main_per_stratum=cfg["main_per_stratum"],pilot_size=cfg["pilot_size"],frame_sha256=sha256_file(ROOT/"data/cleaned_contents.csv"),main_ids=[r["record_id"] for r in sample],pilot_ids=[r["record_id"] for r in pilot])
    lock=ROOT/"data/sample.lock.json"
    if lock.exists() and read_json(lock)!=identity:
        raise ValueError("Regeneration would change the locked sample; preserve the original study inputs.")
    write_json(lock,identity)
    write_csv(ROOT/"data/sample.csv",sample,SAMPLE_FIELDS)
    write_csv(ROOT/"data/pilot.csv",[{k:r[k] for k in ["record_id","file_sha","text_chars"]} for r in pilot],["record_id","file_sha","text_chars"])
    manifest_update("sample",identity)
    print(f"Verified and recreated {len(sample)} main + {len(pilot)} separate pilot IDs.")


if __name__=="__main__":
    draw_sample()
