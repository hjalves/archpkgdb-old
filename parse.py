#!/usr/bin/env python3
import sys
import os
import tarfile
import time


def parse_desc(contents: str) -> dict[str, str | list[str]]:
    """
    Parse the content of a desc file and return it as a structured dictionary.

    The desc file typically contains key-value pairs separated by empty newlines.
    Each key is enclosed in percent signs (e.g., %NAME%) and is followed by its value on
    the next line. The value can span multiple lines until the next key is encountered.
    """
    result: dict[str, str | list[str]] = {}
    for block in contents.split("\n\n"):
        if block:
            header, _, body = block.partition("\n")
            values = body.split("\n")
            assert header.startswith("%") and header.endswith("%"), "Invalid header"
            result[header[1:-1].lower()] = values[0] if len(values) == 1 else values
    return result


def read_pkg_db(file_path: str) -> dict[str, dict[str, str | list[str]]]:
    """
    Read the package database from a .db (tar.gz) file and return it as a dictionary.

    Each package is represented by a subdirectory containing a "desc" file.
    The dictionary keys are the package names, and the values are the parsed desc contents.
    """
    packages = {}
    with tarfile.open(file_path, "r:gz") as tar:
        for member in tar.getmembers():
            if member.isfile() and os.path.basename(member.name) == "desc":
                package = os.path.dirname(member.name)
                reader = tar.extractfile(member)
                assert reader is not None, "Failed to extract desc file"
                contents = reader.read().decode("utf-8")
                packages[package] = parse_desc(contents)
    return packages


def main():
    packages = read_pkg_db(sys.argv[1])
    modified_time = os.path.getmtime(sys.argv[1])
    print(f"Modified time: {time.ctime(modified_time)}")
    print(len(packages))
    print(list(packages.values())[0])


if __name__ == "__main__":
    main()
