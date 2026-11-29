import logging

from workflow import run_evaluate, run_train

logging.basicConfig(level=logging.INFO)


def main():
    # run_train()
    run_evaluate("2f4acfd206f54dfc8e2b57ce91ed8d7e", buy_cost=0, sell_cost=0)


if __name__ == "__main__":
    main()
