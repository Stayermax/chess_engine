import logging

log = logging.getLogger("uci")


def send(line: str) -> None:
    """Write one UCI line to the GUI. Stdout is reserved for the protocol, so never print() anything else."""
    log.debug(">> %s", line)
    print(line, flush=True)
