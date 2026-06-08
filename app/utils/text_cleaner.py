from bs4 import BeautifulSoup
import html
import re


def clean_comment_text(text):
    if not text:
        return ""

    text = html.unescape(text)
    soup = BeautifulSoup(text, "html.parser")
    mentions = []

    # collect mentions
    for mention in soup.find_all(attrs={"data-vss-mention": True}):
        mention_name = mention.get_text(strip=True)
        if mention_name:
            mentions.append(mention_name)
        mention.extract()

    # preserve structure
    for tag in soup.find_all(["br"]):
        tag.replace_with("\n")

    for tag in soup.find_all(["p", "div", "li"]):
        tag.insert_after("\n")

    text = soup.get_text()

    # cleanup spacing
    lines = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)

    cleaned_text = "\n".join(lines)

    # move mentions to top
    if mentions:
        mention_line = "Mentioned: " + ", ".join(mentions)
        cleaned_text = mention_line + "\n" + cleaned_text
    cleaned_text = re.sub(
        r"\n{3,}",
        "\n\n",
        cleaned_text.strip()
    )
    return cleaned_text