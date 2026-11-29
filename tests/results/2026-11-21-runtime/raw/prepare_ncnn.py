"""Expose YOLO's dense logits and xyxy predictions for NCNN conversion."""
from pathlib import Path
import onnx
from onnx import TensorProto, helper

root=Path(__file__).resolve().parent
m=onnx.load(root/"hf-model.onnx")
for dim,value in zip(m.graph.input[0].type.tensor_type.shape.dim,[1,3,640,640]):
    dim.ClearField("dim_param")
    dim.dim_value=value
outputs=["/model.23/Concat_7_output_0","/model.23/Mul_5_output_0"]
for name,channels in zip(outputs,[80,4]):
    m.graph.value_info.append(helper.make_tensor_value_info(name,TensorProto.FLOAT,[1,channels,8400]))
extracted=onnx.utils.Extractor(m).extract_model(["pixel_values"],outputs)
onnx.checker.check_model(extracted)
onnx.save(extracted,root/"dense.onnx")
print("Dense outputs expose the same one-to-one head. Top-300 selection runs in NumPy.")

