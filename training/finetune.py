"""Train a separate Qwen2.5 LoRA adapter for offline tool selection."""
from pathlib import Path
import argparse,json
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer,Trainer,TrainingArguments
from peft import LoraConfig,get_peft_model

parser=argparse.ArgumentParser()
parser.add_argument('model',help='Local Qwen2.5-1.5B-Instruct transformers folder')
parser.add_argument('output',help='New empty folder for adapter')
args=parser.parse_args()
if Path(args.output).exists():raise SystemExit('Choose a new output folder.')
tok=AutoTokenizer.from_pretrained(args.model,local_files_only=True)
model=AutoModelForCausalLM.from_pretrained(args.model,local_files_only=True,torch_dtype=torch.float32)
model.config.use_cache=False
model=get_peft_model(model,LoraConfig(task_type='CAUSAL_LM',r=8,lora_alpha=16,target_modules=['q_proj','v_proj'],lora_dropout=0.05))
model.enable_input_require_grads()
rows=[]
for line in Path(__file__).with_name('questions.jsonl').read_text(encoding='utf8').splitlines():
    chat=json.loads(line)['messages']
    prefix=tok.apply_chat_template(chat[:-1],tokenize=True,add_generation_prompt=True)
    ids=tok.apply_chat_template(chat,tokenize=True)
    assert ids[:len(prefix)]==prefix and len(ids)>len(prefix)
    rows.append(dict(input_ids=ids,attention_mask=[1]*len(ids),labels=[-100]*len(prefix)+ids[len(prefix):]))
assert len(rows)==1000
settings=TrainingArguments(output_dir=args.output,num_train_epochs=1,learning_rate=0.0001,
    per_device_train_batch_size=1,gradient_accumulation_steps=8,gradient_checkpointing=True,
    logging_steps=10,save_strategy='no',report_to='none',seed=36)
trainer=Trainer(model=model,args=settings,train_dataset=rows)
trainer.train()
model.save_pretrained(args.output)
tok.save_pretrained(args.output)
