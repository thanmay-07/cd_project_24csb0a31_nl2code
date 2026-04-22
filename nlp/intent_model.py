import torch
import torch.nn as nn
from transformers import BertModel, BertTokenizer
from config.labels import INTENT_ID2LABEL, ACTION_ID2LABEL, ENTITY_ID2LABEL


class IntentActionEntityModel(nn.Module):

    def __init__(self, num_intents, num_actions, num_entities):
        super().__init__()

        self.bert = BertModel.from_pretrained("bert-base-uncased")

        hidden_size = self.bert.config.hidden_size

        self.intent_classifier = nn.Linear(hidden_size, num_intents)
        self.action_classifier = nn.Linear(hidden_size, num_actions)
        self.entity_classifier = nn.Linear(hidden_size, num_entities)

    def forward(self, input_ids, attention_mask):

        outputs = self.bert(
            input_ids=input_ids,
            attention_mask=attention_mask
        )

        pooled = outputs.pooler_output

        intent_logits = self.intent_classifier(pooled)
        action_logits = self.action_classifier(pooled)
        entity_logits = self.entity_classifier(pooled)

        return intent_logits, action_logits, entity_logits


def predict(model, tokenizer, text):

    encoding = tokenizer(
        text,
        return_tensors="pt",
        truncation=True,
        padding=True
    )

    with torch.no_grad():

        intent_logits, action_logits, entity_logits = model(
            encoding["input_ids"],
            encoding["attention_mask"]
        )

    intent_id = torch.argmax(intent_logits).item()
    action_id = torch.argmax(action_logits).item()
    entity_id = torch.argmax(entity_logits).item()

    return {
        "intent": INTENT_ID2LABEL[intent_id],
        "action": ACTION_ID2LABEL[action_id],
        "entity": ENTITY_ID2LABEL[entity_id]
    }