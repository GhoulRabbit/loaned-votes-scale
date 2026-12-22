"""Recreate the paper's results using Python 3.12 and the standard library."""
import argparse
from pathlib import Path

import analysis
import blocks
import design
import exhibits
import frontier
import geometry
import units
import tests
from ledger import BASE, panel, checksum

EXPECTED = '304042dcd5eee5412525d45bd673bbc21aac9501af469338cc3dccdc7f95ba87'


def produce(cache):
    if not __debug__:
        raise RuntimeError('Run without Python optimization')
    tests.check()
    if checksum(BASE / 'data/march.csv') != EXPECTED:
        raise ValueError('The March crosswalk differs from the archived extract.')
    for filename, digest in {
        'other_positions.csv':'4fc8a78c6214c8ae7dbfdfde6b5beec993ccea9ca14d7757a537f71133cff993',
        'starts.csv':'77eb5ed29908c313feacda4739b91bab3f33437bc966fd4b158484969c438209'
    }.items():
        if checksum(BASE/'data'/filename) != digest:
            raise ValueError('Check input ' + filename)
    books, audit = panel(cache)
    strict, _ = panel(cache, strict=True)
    outputs = analysis.outputs(books, audit, strict)
    for more in (blocks.outputs(cache,design.fitted(books['S'])),units.outputs(books),
                 frontier.outputs(books),geometry.outputs(books)):
        assert outputs.keys().isdisjoint(more)
        outputs.update(more)
    tests.check_outputs(outputs)
    out = {'results/'+k: v for k, v in outputs.items()}
    out['exhibits.tex'] = exhibits.exhibits(outputs, books)
    return {name: s.encode('utf8') for name,s in out.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=BASE/'cache')
    parser.add_argument('--output', type=Path, help='Write a new results directory.')
    args = parser.parse_args()
    artifacts = produce(args.cache)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output/'results').mkdir()
        for rel, blob in artifacts.items():
            (args.output / rel).write_bytes(blob)
        print('Rebuilt', len(artifacts)-1, 'CSV files and the LaTeX exhibits.')
    else:
        for rel, blob in artifacts.items():
            if (BASE/rel).read_bytes() != blob:
                raise ValueError(f'Replication mismatch in {rel}')
        print(f'{len(artifacts)-1} result files and the LaTeX exhibits match byte for byte.')
