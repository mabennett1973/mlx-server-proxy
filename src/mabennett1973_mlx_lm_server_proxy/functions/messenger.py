def print_heading(text):
    print()
    print("=" * 60)
    print(f" {text}")
    print("=" * 60)
    print()

def print_section(text):
    print()
    print("+" * 60)
    print(f" {text}")
    print("+" * 60)
    print()


def print_failure(message, critical=True):
    print()
    print('-' * 20, 'FAILURE', '-' * 20)
    print(f"✗ {message}")
    print('-' * 49)
    print()

    if critical:
        raise SystemExit(1)


def print_status_ok(message):
    print()
    print('-' * 20, 'OK', '-' * 25)
    print(f"✓ {message}")
    print('-' * 49)
    print()


def print_message(message):
    print()
    print(f"ℹ {message}")
    print()

