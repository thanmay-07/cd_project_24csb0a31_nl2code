import pandas as pd
from datasets import Dataset
from transformers import T5Tokenizer, T5ForConditionalGeneration
from transformers import Trainer, TrainingArguments


df = pd.read_csv("data/constraint_dataset/train.csv")

dataset = Dataset.from_pandas(df)

tokenizer = T5Tokenizer.from_pretrained("t5-small")


def preprocess(example):

    model_input = tokenizer(
        example["input"],
        padding="max_length",
        truncation=True,
        max_length=64
    )

    labels = tokenizer(
        example["target"],
        padding="max_length",
        truncation=True,
        max_length=64
    )

    model_input["labels"] = labels["input_ids"]

    return model_input


dataset = dataset.map(preprocess)

model = T5ForConditionalGeneration.from_pretrained("t5-small")

training_args = TrainingArguments(
    output_dir="models/constraint_model",
    num_train_epochs=5,
    per_device_train_batch_size=4
)

trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=dataset
)

trainer.train()

model.save_pretrained("models/constraint_model")
tokenizer.save_pretrained("models/constraint_model")