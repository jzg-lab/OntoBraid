"""Private per-run memory. Only observations and past attempts enter these adapters."""

import json
import os
import subprocess


class Graph:
    def __init__(self, root, folder, review):
        self.binary = root / "engine/target/debug/examples/graph"
        self.db = folder / "kernel.sqlite"
        self.review = review

    def exchange(self, obj):
        print(json.dumps(obj), file=self.proc.stdin, flush=True)
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("kernel closed without a response")
        return json.loads(line)

    def recall(self, n, terms):
        self.proc = subprocess.Popen(
            [self.binary, self.db],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env={"PATH": "/usr/bin:/bin"},
        )
        return self.exchange(dict(n=n, terms=terms, review=self.review))

    def finish(self, schema, note, trace):
        info = self.exchange(dict(schema=schema, note=note, trace=trace))
        self.proc.stdin.close()
        self.proc.stdout.close()
        if self.proc.wait(timeout=10):
            raise RuntimeError("kernel commit")
        return info


class MiniLM:
    def __init__(self, root):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tok = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tok.enable_truncation(max_length=256)
        self.tok.no_padding()
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = opt.inter_op_num_threads = 1
        self.model = ort.InferenceSession(
            str(root / "model.onnx"), opt, providers=["CPUExecutionProvider"]
        )

    def embed(self, text, memory_action=None):
        import numpy as np

        e = self.tok.encode(text)
        inputs = dict(
            input_ids=[e.ids],
            attention_mask=[e.attention_mask],
            token_type_ids=[e.type_ids],
        )
        outputs = self.model.run(
            None, {k: np.asarray(v, dtype=np.int64) for k, v in inputs.items()}
        )
        vec = outputs[0][0].mean(axis=0)
        return (vec / np.linalg.norm(vec)).tolist()


class Vector:
    def __init__(self, root, folder):
        if os.environ.get("MEM0_TELEMETRY") != "False":
            raise RuntimeError("turn off telemetry first")
        from mem0 import Memory

        # The SDK requires provider constructors even when infer=False.
        # Neither placeholder client can contact a remote endpoint.
        local = dict(api_key="disabled", openai_base_url="http://127.0.0.1:1/v1")
        self.mem = Memory.from_config(
            dict(
                history_db_path=str(folder / "history.sqlite"),
                vector_store=dict(
                    provider="qdrant",
                    config=dict(path=str(folder / "vectors"), embedding_model_dims=384),
                ),
                llm=dict(provider="openai", config=local),
                embedder=dict(
                    provider="openai", config=dict(**local, embedding_dims=384)
                ),
            )
        )
        self.mem.embedding_model = MiniLM(root)
        self.mem.llm = None

    def add(self, note):
        result = self.mem.add(json.dumps(note), user_id="analyst", infer=False)
        if len(result["results"]) != 1:
            raise RuntimeError("memory insert")

    def search(self, question):
        hits = self.mem.search(
            query=question, filters=dict(user_id="analyst"), top_k=3
        )["results"]
        return [json.loads(hit["memory"]) for hit in hits]

    def close(self):
        self.mem.vector_store.client.close()
