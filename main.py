import logging

from workflow import run_evaluate, run_predict, run_train

logging.basicConfig(level=logging.INFO)


def main():
    # run_id = run_train()
    run_evaluate("20261130T072233916104Z", buy_cost=0, sell_cost=0)
    run_predict("20261130T072233916104Z")


if __name__ == "__main__":
    main()
