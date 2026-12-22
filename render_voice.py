"""Generate only fixed Telugu prompts. No caller data goes to this model."""
from pathlib import Path
from desk import clips

def render(model,description_tokenizer,tokenizer,torch,sf,device):
    description = "Lalitha speaks clearly and warmly at a moderate speed in a quiet studio. Her voice is close and very clear."
    desc = description_tokenizer(description,return_tensors='pt').to(device)
    Path('audio').mkdir(exist_ok=True)
    with torch.inference_mode():
        for name,text in clips():
            prompt = tokenizer(text,return_tensors='pt').to(device)
            output = model.generate(input_ids=desc.input_ids,attention_mask=desc.attention_mask,
                                    prompt_input_ids=prompt.input_ids,prompt_attention_mask=prompt.attention_mask)
            wav = output.detach().cpu().numpy().squeeze()
            target = Path('audio')/name
            tmp = target.with_suffix('.partial.wav')
            sf.write(tmp,wav,model.config.sampling_rate,subtype='PCM_16')
            tmp.replace(target)
            print(target,text)

if __name__=='__main__':
    import torch
    import soundfile as sf
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer
    name = 'ai4bharat/indic-parler-tts'
    device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
    model = ParlerTTSForConditionalGeneration.from_pretrained(name).to(device).eval()
    render(model,AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path),
           AutoTokenizer.from_pretrained(name),torch,sf,device)
