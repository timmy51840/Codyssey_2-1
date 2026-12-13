"""여러 날짜가 뒤섞인 일괄 등록도 메모리 사용량을 제한한다."""

from collections.abc import Iterable, Iterator
from dataclasses import asdict
from heapq import merge
from itertools import islice
from operator import attrgetter
from pathlib import Path
from tempfile import TemporaryDirectory

from .models import Transaction
from .storage import read_transactions, write_rows

CHUNK_SIZE = 1024


def newest(*streams: Iterable[Transaction]) -> Iterator[Transaction]:
    """이미 정렬된 흐름을 각 흐름에서 한 건씩만 미리 읽어 합친다."""
    return merge(*streams, key=attrgetter("order"), reverse=True)


def ordered_batch(rows: Iterable[Transaction], directory: Path) -> Iterator[Transaction]:
    """작은 묶음은 메모리에서, 큰 묶음은 정렬된 임시 파일끼리 병합한다."""
    source = iter(rows)
    batch = list(islice(source, CHUNK_SIZE))
    if len(batch) < CHUNK_SIZE:
        yield from sorted(batch, key=attrgetter("order"), reverse=True)
        return

    with TemporaryDirectory(dir=directory) as work:
        # 각 단계에 파일을 하나만 둬서 행 수가 늘어도 동시에 여는 파일 수를 제한한다.
        levels: dict[int, Path] = {}
        index = 0
        while batch:
            batch.sort(key=attrgetter("order"), reverse=True)
            current = Path(work) / f"{index}.jsonl"
            write_rows(current, (asdict(tx) for tx in batch))
            level = 0
            while level in levels:
                previous = levels.pop(level)
                combined = Path(work) / f"{index}-{level}.jsonl"
                pair = newest(read_transactions(previous), read_transactions(current))
                write_rows(combined, (asdict(tx) for tx in pair))
                previous.unlink()
                current.unlink()
                current = combined
                level += 1
            levels[level] = current
            index += 1
            batch = list(islice(source, CHUNK_SIZE))

        yield from newest(*(read_transactions(path) for path in levels.values()))
