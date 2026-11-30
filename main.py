import logging

from workflow import run_evaluate, run_train

logging.basicConfig(level=logging.INFO)


def main():
    run_id = run_train()
    run_evaluate(run_id, buy_cost=0, sell_cost=0)


if __name__ == "__main__":
    main()
