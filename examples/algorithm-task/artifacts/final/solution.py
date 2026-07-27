def binary_search(values: list[int], target: int) -> int:
    """Return the index of target in sorted values, or -1 when absent."""
    low = 0
    high = len(values) - 1
    while low <= high:
        middle = (low + high) // 2
        value = values[middle]
        if value == target:
            return middle
        if value < target:
            low = middle + 1
        else:
            high = middle - 1
    return -1
