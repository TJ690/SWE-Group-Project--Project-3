from huggingface_hub import snapshot_download

local_dir = snapshot_download(
    repo_id="mvaccargiu/gitskills",
    repo_type="dataset",
    revision="ebab17454a7c236f8f26b183567f1a126f42e3f8",  # the snapshot used in Sprints 1-3
    local_dir="./gitskills_data",   # wherever you have space
)
print(local_dir)