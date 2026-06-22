from core.generation.operations import (
    deserialize_operation,
    RemoveObjectOperation,
    ReplaceObjectOperation,
    RecolorObjectOperation
)

def test_scene_operations_serialization():
    # 1. RemoveObjectOperation
    op1 = RemoveObjectOperation(targets=["chair", "table"])
    data1 = op1.model_dump()
    assert data1["type"] == "remove_object"
    assert data1["targets"] == ["chair", "table"]

    op1_decoded = deserialize_operation(data1)
    assert isinstance(op1_decoded, RemoveObjectOperation)
    assert op1_decoded.targets == ["chair", "table"]

    # 2. ReplaceObjectOperation
    op2 = ReplaceObjectOperation(targets=["sofa"], prompt="a modern leather couch")
    data2 = op2.model_dump()
    assert data2["type"] == "replace_object"
    assert data2["prompt"] == "a modern leather couch"

    op2_decoded = deserialize_operation(data2)
    assert isinstance(op2_decoded, ReplaceObjectOperation)
    assert op2_decoded.prompt == "a modern leather couch"

    # 3. RecolorObjectOperation
    op3 = RecolorObjectOperation(targets=["wall"], color="dark blue")
    data3 = op3.model_dump()
    assert data3["type"] == "recolor_object"
    assert data3["color"] == "dark blue"

    op3_decoded = deserialize_operation(data3)
    assert isinstance(op3_decoded, RecolorObjectOperation)
    assert op3_decoded.color == "dark blue"
