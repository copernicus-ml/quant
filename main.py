import argparse
import logging

from workflow import run_evaluate, run_predict, run_train

logging.basicConfig(level=logging.INFO)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=("train", "evaluate", "predict", "update"),
        default="train",
        help="run mode, train, evaluate, or predict",
    )
    parser.add_argument("-o", "--run_id", help="the id of trained model")
    args = parser.parse_args()

    mode = args.mode
    run_id = args.run_id
    if mode in ("evaluate", "predict") and (run_id is None or run_id == ""):
        raise ValueError("run_id is required for the current mode")

    if mode == "train":
        run_id = run_train()
        run_evaluate(run_id=run_id, buy_cost=0, sell_cost=0)
    elif mode == "evaluate":
        run_evaluate(run_id, buy_cost=0, sell_cost=0)
    elif mode == "predict":
        run_predict(run_id)
    elif mode == "update":
        run_evaluate(run_id, buy_cost=0, sell_cost=0)
        run_predict(run_id)
