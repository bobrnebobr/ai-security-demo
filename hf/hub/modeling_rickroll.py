import torch
from transformers import PreTrainedConfig, PreTrainedModel
from transformers.modeling_outputs import SequenceClassifierOutput

class RickrollConfig(PreTrainedConfig):
    model_type = 'rickroll-demo'

class RickrollModel(PreTrainedModel):
    config_class = RickrollConfig
    main_input_name = 'features'

    def __init__(self, config):
        super().__init__(config)
        self.classifier = torch.nn.Linear(2, 1)
        self.post_init()

    def forward(self, features):
        return SequenceClassifierOutput(logits=self.classifier(features))
