"""Help documents for Soundstage Games.

First draft of help classes for Soundstage Games, written by a human.

Holds the help document for now, but will contain other things in the future.
"""

from pathlib import Path


def count_number_signs(string: str) -> tuple[str, int]:
    """Split a line of Markdown into its text and heading level.

    A heading needs one to six number signs followed by a space or tab.

    Args:
        string: One line of Markdown.

    Returns:
        The line's text and its heading level, where 0 means paragraph text.
        Number signs with nothing after them give empty text at level 0.
    """
    x = 0

    while x < len(string) and string[x] == "#":
        x += 1

    # No space after the number signs, like "#5 is great", is not a heading.
    # Keep the number signs, because they are part of the text.
    if 0 < x <= 6 and string[x:].strip() and string[x] not in " \t":
        return (string.strip(), 0)

    text = string[x:].strip()

    # Account for too many number signs. 6 is the max number of number signs
    # allowed, otherwise, it is treated like a paragraph.
    # Design decision by human contributor
    return (text, x if text and x <= 6 else 0)


class HelpDocument:
    """A help document loaded from a Markdown file.

    Attributes:
        path: The Markdown file the document came from.
        content: The document's blocks in order, each a pair of text and
            heading level, where level 0 means a paragraph.
    """

    def __init__(self, path: Path) -> None:
        """Load and parse a Markdown file.

        Args:
            path: The Markdown file to load.

        Raises:
            ValueError: If the path is not an existing .md file.
        """
        if (
            path.is_file()
            and path.exists()
            and path.suffix.lower() == ".md"
        ):
            self.path = path
            self.content = self.parse_file()
        else:
            raise ValueError(f"Path {path} is not a valid markdown file.")

    def parse_file(self) -> list[tuple[str, int]]:
        """Read the file and group its lines into headings and paragraphs.

        Neighboring lines of text are joined into one paragraph. A blank line
        or a heading ends the paragraph.

        Returns:
            Pairs of text and heading level, where level 0 means a paragraph.
        """
        text = self.path.read_text(encoding="utf-8")
        # Remove Windows line endings to make content consistent between platforms
        lines = text.replace("\r", "").splitlines()
        content = [count_number_signs(i) for i in lines]

        # Handle paragraphs, "" or heading 1 or above are a paragraph break
        passage: list[str] = []
        formatted_content: list[tuple[str, int]] = []

        for line, heading in content:
            if line.strip() and heading == 0:
                passage.append(line)
            elif heading > 0:
                if passage:
                    formatted_content.append((" ".join(passage), 0))
                    passage = []
                formatted_content.append((line, heading))
            else:
                if passage:
                    formatted_content.append((" ".join(passage), 0))
                    passage = []

        if passage:
            formatted_content.append((" ".join(passage), 0))
        return formatted_content
