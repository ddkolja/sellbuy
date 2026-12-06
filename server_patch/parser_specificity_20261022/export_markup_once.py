import asyncio

from parser_module import run_export


if __name__ == '__main__':
    print(asyncio.run(run_export('markup')))
