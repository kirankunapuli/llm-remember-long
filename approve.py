"""Review and confirm a staged instruction change outside the model's tool surface."""
import argparse
import json
import os

from memory import Memory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proposal_id")
    parser.add_argument("--db", default=os.environ.get("MEMORY_DB", "memory.sqlite"))
    args = parser.parse_args()
    memory = Memory(args.db)
    print(json.dumps(memory.read_proposal(args.proposal_id), indent=2))
    if input("Type approve to confirm this exact change: ") == "approve":
        print(json.dumps(memory.approve(args.proposal_id), indent=2))


if __name__ == "__main__":
    main()
