"""Pin and adapt the official VieNeu trainer for held-out validation and local resume."""
import hashlib
from pathlib import Path

OFFICIAL_SHA256 = "70e8ac34be5e4fc6fe6089b6c65ad96804e164490282fad894d43c39ed3495fa"

# The original trainer checkpoints PEFT weights. Save runtime state at the same optimizer
# boundary, and use a per-epoch loader seed to reconstruct the unconsumed batch order.
HOOKS = (
    ("import math\n", "import math\nimport os\n"),
    ('    rng = np.random.default_rng(args.seed); torch.manual_seed(args.seed)',
     '''    rng = np.random.default_rng(args.seed); torch.manual_seed(args.seed)
    validation = os.environ["VOICE_VALIDATION_PARQUET"]
    resume = os.environ.get("VOICE_RESUME_CHECKPOINT")
    identity = os.environ["VOICE_TRAINING_IDENTITY"]'''),
    ("    n_train = sum", '''    if resume:
        from peft import set_peft_model_state_dict
        from safetensors.torch import load_file
        found = set_peft_model_state_dict(peft_model, load_file(str(Path(resume) / "adapter_model.safetensors")))
        if found.unexpected_keys:
            raise ValueError(f"Unexpected adapter keys: {found.unexpected_keys}")
    n_train = sum'''),
    ('''    n_eval = max(1, int(len(rows) * args.eval_ratio)) if len(rows) >= 20 else 0
    eval_rows, train_rows = rows[:n_eval], rows[n_eval:]''',
     '''    train_rows, eval_rows = rows, load_rows(safe_path(validation))
    if not eval_rows:
        raise ValueError("An independent validation split is required.")
    loader_generator = torch.Generator()'''),
    ("shuffle=True, drop_last=False,", "shuffle=True, generator=loader_generator, drop_last=False,"),
    ("    if eval_loader:\n        l0, a0", "    if eval_loader and not resume:\n        l0, a0"),
    ("\n    run_loss, run_m = 0.0,", '''
    if resume:
        state = torch.load(Path(resume) / "resume.pt", map_location="cpu", weights_only=True)
        if state["identity"] != identity or state["step"] >= total_steps:
            raise ValueError("Checkpoint is complete or training data, settings or upstream revision changed.")
        step, micro = state["step"], state["micro"]
        optim.load_state_dict(state["optimizer"])
        sched.load_state_dict(state["scheduler"])
        torch.set_rng_state(state["cpu_rng"])
        torch.cuda.set_rng_state_all(state["cuda_rng"])
    def save_training_state(folder):
        save_adapter(peft_model, folder, tokenizer)
        temp = folder / "resume.partial"
        torch.save({"identity": identity, "step": step, "micro": micro,
                    "optimizer": optim.state_dict(), "scheduler": sched.state_dict(),
                    "cpu_rng": torch.get_rng_state(), "cuda_rng": torch.cuda.get_rng_state_all()}, temp)
        temp.replace(folder / "resume.pt")
    run_loss, run_m = 0.0,'''),
    ('''    while not done:
        for batch in train_loader:''',
     '''    epoch, discard = divmod(micro, len(train_loader))
    while not done:
        loader_generator.manual_seed(args.seed + epoch)
        for batch_index, batch in enumerate(train_loader):
            if batch_index < discard:
                continue'''),
    ('''                save_adapter(peft_model, out_dir / f"checkpoint-{step}", tokenizer)''',
     '''                save_training_state(out_dir / f"checkpoint-{step}")'''),
    ('''                break

    save_adapter(peft_model, out_dir / "adapter", tokenizer)''',
     '''                break
        discard = 0
        epoch += 1

    save_training_state(out_dir / "adapter")'''),
)


def adapted_trainer(source, target):
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != OFFICIAL_SHA256:
        raise ValueError("VieNeu trainer changed upstream. Pin the verified source before adapting.")
    code = raw.decode()
    for anchor, replacement in HOOKS:
        if code.count(anchor) != 1:
            raise ValueError(f"Upstream hook must match once: {anchor!r}")
        code = code.replace(anchor, replacement, 1)
    compile(code, str(target), "exec")
    target.write_text(code, encoding="utf-8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    adapted_trainer(args.upstream, args.target)
