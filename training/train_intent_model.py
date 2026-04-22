import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pandas as pd
import torch
from torch.utils.data import Dataset, DataLoader
from transformers import BertTokenizer
import torch.nn as nn

from nlp.intent_model import IntentActionEntityModel
from config.labels import INTENT_LABELS, ACTION_LABELS, ENTITY_LABELS


# load dataset
df = pd.read_csv("data/intent_dataset/train.csv")


# convert text labels → numeric labels
df["intent"] = df["intent"].map(INTENT_LABELS)
df["action"] = df["action"].map(ACTION_LABELS)
df["entity"] = df["entity"].map(ENTITY_LABELS)


tokenizer = BertTokenizer.from_pretrained("bert-base-uncased")


class IntentDataset(Dataset):

    def __init__(self, dataframe):

        self.texts = dataframe["text"].tolist()
        self.intents = dataframe["intent"].tolist()
        self.actions = dataframe["action"].tolist()
        self.entities = dataframe["entity"].tolist()

    def __len__(self):
        return len(self.texts)

    def __getitem__(self, idx):

        encoding = tokenizer(
            self.texts[idx],
            truncation=True,
            padding="max_length",
            max_length=32,
            return_tensors="pt"
        )

        return {
            "input_ids": encoding["input_ids"].squeeze(),
            "attention_mask": encoding["attention_mask"].squeeze(),
            "intent": torch.tensor(self.intents[idx]),
            "action": torch.tensor(self.actions[idx]),
            "entity": torch.tensor(self.entities[idx])
        }


dataset = IntentDataset(df)

loader = DataLoader(dataset, batch_size=8, shuffle=True)


model = IntentActionEntityModel(
    num_intents=len(INTENT_LABELS),
    num_actions=len(ACTION_LABELS),
    num_entities=len(ENTITY_LABELS)
)


optimizer = torch.optim.Adam(model.parameters(), lr=2e-5)
loss_fn = nn.CrossEntropyLoss()


for epoch in range(3):

    for batch in loader:

        input_ids = batch["input_ids"]
        attention_mask = batch["attention_mask"]

        intent_labels = batch["intent"]
        action_labels = batch["action"]
        entity_labels = batch["entity"]

        intent_logits, action_logits, entity_logits = model(
            input_ids,
            attention_mask
        )

        loss1 = loss_fn(intent_logits, intent_labels)
        loss2 = loss_fn(action_logits, action_labels)
        loss3 = loss_fn(entity_logits, entity_labels)

        loss = loss1 + loss2 + loss3

        optimizer.zero_grad()
        loss.backward()
        optimizer.step()

    print("Epoch finished")


torch.save(model.state_dict(), "models/intent_model/model.pt")

print("Training complete. Model saved.")