# Do public RAG projects lose text during indexing?

An embedding model reads only a fixed number of tokens. If a chunk is longer, many tools cut the rest without an error.
That text is stored, but search can never match it.

This check asks how common that is with **default settings**. The rules below were published before any project was
looked at. The commit history shows the order.

## The rule for choosing projects

Search GitHub for: topic `rag`, main language Python, not archived, not a fork, pushed after 2026-06-24.

Take two groups, because large projects and small ones may behave differently:

- **Large:** more than 2,000 stars.
- **Small:** 50 to 500 stars.

Sort each group by stars, highest first. Walk down the list and take the **first 5** in each group that meet all of these:

1. It indexes documents with default settings, without the user writing code to choose them. This leaves out plain
   libraries, papers, courses, lists and benchmarks.
2. The default embedding model can be read from the code or the shipped configuration.
3. The default chunk size can be read there too, and it has a fixed limit.
4. The embedding model has a published input limit.

Every project that is skipped is listed with the reason. Where several setups exist, use the one a fresh install gets
without changes.

## How loss is measured

- **Text:** three Wikipedia articles at fixed revisions (Machine learning, Artificial intelligence, Deep learning), using
  headings and paragraphs only. Reference lists and menus are left out, because they contain more tokens per word and
  would exaggerate the loss.
- **Splitting:** the same library and settings the project uses, or a small copy of its logic if it wrote its own.
- **Counting:** the model's own tokenizer. If that isn't public, a stand-in is used and the result is marked approximate.
- **Lost share:** tokens beyond the model's limit, divided by all tokens.
- **Proof:** for each affected project, change only the text beyond the limit and embed the chunk again with the real
  library. If the two vectors are identical, that text has no effect on search.

Nothing from the projects is run. Their code is only read.

## The pass mark

- **Affected** means a lost share of **10% or more**, with no error shown to the user.
- **Fewer than 2 of 10 affected:** stop and rethink the idea.

The owner's own `rag-pipeline` is measured as a known example and is **not** counted in the 10.

## Known limits, before starting

- Ten projects can show that a problem exists. They can't give a reliable percentage for all RAG projects.
- Projects without the `rag` topic, or not in Python, are missed.
- Defaults are measured, not what each user has configured.
- The text is English prose. Other languages and source code split into tokens differently.
