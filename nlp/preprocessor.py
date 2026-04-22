import spacy

nlp = spacy.load("en_core_web_sm")

def preprocess(text):

    text = text.lower()

    command_part = text
    constraint_part = ""

    # split at WHERE
    if "where" in text:
        command_part, constraint_part = text.split("where", 1)

    doc = nlp(command_part)

    tokens = []

    for token in doc:
        # remove only stop words and punctuation
        if not token.is_stop and not token.is_punct:
            tokens.append(token.lemma_)

    cleaned_command = " ".join(tokens)

    return cleaned_command.strip(), constraint_part.strip()