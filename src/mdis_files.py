"""MDIS에서 받은 지역별고용조사 B형 파일을 data/raw/mdis/regional_B_{연도}H{1|2}.csv 로 정리한다.

사용법 (저장소 루트에서):
    python -m src.mdis_files <받은 파일이나 폴더> [...]

- zip 파일은 풀어서 안의 CSV를 쓴다.
- 반기는 파일 안의 `조사연월` 값으로 정한다(파일명은 보지 않는다).
- 한 CSV에 여러 반기가 섞여 있으면 반기별로 나눠 저장한다.
- 이미 같은 이름의 파일이 있으면 건너뛴다(--overwrite로 덮어쓰기).
"""

import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import pandas as pd

from src import config

DEST = config.DATA_RAW / "mdis"
ENC = "cp949"
NEEDED = ["조사연월", "만연령", "3자리_8차직업소분류코드"]
WEIGHT = ["시도전국가중값", "시도가중값"]


def period_name(ym: str) -> str:
    year, month = ym[:4], int(ym[4:6])
    return f"regional_B_{year}H{1 if month <= 6 else 2}.csv"


def find_csvs(paths, workdir: Path):
    for p in map(Path, paths):
        if p.is_dir():
            yield from find_csvs(sorted(p.iterdir()), workdir)
        elif p.suffix.lower() == ".zip":
            out = Path(tempfile.mkdtemp(dir=workdir))
            with zipfile.ZipFile(p) as z:
                z.extractall(out)
            yield from find_csvs([out], workdir)
        elif p.suffix.lower() == ".csv":
            yield p


def handle(csv: Path, overwrite: bool):
    try:
        header = pd.read_csv(csv, encoding=ENC, nrows=0).columns
    except UnicodeDecodeError:
        print(f"[건너뜀] {csv.name}: CP949가 아님 (MDIS 원자료가 아닌 듯)")
        return
    missing = [c for c in NEEDED if c not in header]
    if missing or not any(w in header for w in WEIGHT):
        print(f"[건너뜀] {csv.name}: 필요한 열 없음 {missing or WEIGHT} — B형_전국_소분류, 전체 항목, 항목명 포함으로 받았는지 확인")
        return

    yms = pd.read_csv(csv, encoding=ENC, usecols=["조사연월"], dtype=str)["조사연월"]
    targets = {period_name(ym) for ym in yms.unique()}
    todo = [t for t in sorted(targets) if overwrite or not (DEST / t).exists()]
    for t in sorted(targets - set(todo)):
        print(f"[있음]   {t} (원본 {csv.name}) — 덮어쓰려면 --overwrite")
    if not todo:
        return

    if len(targets) == 1:
        shutil.copyfile(csv, DEST / todo[0])
        print(f"[저장]   {todo[0]}  ← {csv.name} ({len(yms):,}행)")
        return

    # 여러 반기가 섞인 파일: 반기별로 나눠 원본과 같은 CP949로 저장
    written = set()
    for chunk in pd.read_csv(csv, encoding=ENC, dtype=str, chunksize=200_000):
        for t, part in chunk.groupby(chunk["조사연월"].map(period_name)):
            if t not in todo:
                continue
            part.to_csv(DEST / t, mode="a" if t in written else "w", header=t not in written, index=False, encoding=ENC)
            written.add(t)
    counts = yms.map(period_name).value_counts()
    for t in todo:
        print(f"[저장]   {t}  ← {csv.name}에서 나눔 ({counts[t]:,}행)")


def main(argv):
    overwrite = "--overwrite" in argv
    paths = [a for a in argv if a != "--overwrite"]
    if not paths:
        sys.exit(__doc__)
    DEST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        for csv in find_csvs(paths, Path(work)):
            handle(csv, overwrite)

    have = sorted(p.name for p in DEST.glob("regional_B_*.csv"))
    want = [f"regional_B_{y}H{h}.csv" for y in range(2019, 2026) for h in (1, 2)]
    lack = [w for w in want if w not in have]
    print(f"\n{DEST}: {len(have)}개 파일")
    print("빠진 반기(2019 상~2025 하):", ", ".join(lack) if lack else "없음 — 02 노트북 1부를 실행하면 됨")


if __name__ == "__main__":
    main(sys.argv[1:])
