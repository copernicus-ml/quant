import logging

from workflow import run_train

logging.basicConfig(level=logging.INFO)


def main():
    run_train()


if __name__ == "__main__":
    main()
