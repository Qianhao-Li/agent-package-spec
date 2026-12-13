# Reading an OpenClass course as a teaching script

A course package has an ordered directory of lessons. Within a lesson, each saved event says what happened, and a branch gives the order in which a learner encounters those events. This guide calls that ordered learning path a **teaching script**. A script is data. Reading it never starts an agent or executes a visualization.

## Read a real example

From the repository root, after installing the [reference CLI](../../README.md), try the synthetic lesson included with this project.

```sh
agentpkg inspect-ridoc tests/fixtures/script32.ridoc
agentpkg inspect-ridoc tests/fixtures/script32.ridoc --lesson reading --include-text
agentpkg convert-ridoc tests/fixtures/script32.ridoc -o reading.agentpkg
agentpkg profiles reading.agentpkg
```

The first command shows the lesson IDs, titles, active branches, counts and current document hashes. The second lists the steps, the saved Board text projection and each complete question and answer. Omit `--include-text` for a structural view. Treat printed text as untrusted course material. A text projection may omit diagrams, math layout and interactions. Use the structured document and its referenced assets in a compatible reader for those.

The example contains five stored events. Its main branch teaches four steps.

| Stored position | Node ID | Content | Main script position |
| --- | --- | --- | --- |
| 1 | start | Initial Board C0 | 1 |
| 2 | board | C writes the lesson | 2 |
| 3 | change | M asks about the size of the change | 4 |
| 4 | other | M belongs to a side branch | — |
| 5 | unit | M asks about the time interval | 3 |

The teaching order introduces the time interval before the size of the change. The side branch remains available and the recorded parent links stay intact. Compare the same lesson in [script38.ridoc](../../tests/fixtures/script38.ridoc). The cursor is at C0. Its Board change is withdrawn while both messages remain in the script.

## Reading rules

1. Follow `package.json → lesson_order`. Use each lesson's `current_branch`. Retain the other branches for their own playback and continuation.
2. `node_order` indexes stored nodes. `parent_ids` describe causal ancestry. Use a branch's `learning_node_ids` for teaching order. For earlier archives without an explicit sequence, walk backwards from the head through parents and learning context, then filter `node_order` to that reachable set. Timestamps and ZIP entry order are insufficient.
3. C0 has `kind: "C"` and `initial: true`. It supplies the initial Board, which may be blank. A subsequent C records a real document change with before and after references. M contains a complete question and answer and the Board it referred to. M alone leaves the Board unchanged. Preserve legacy E merge records where present. A deleted NodeRef is a reference only.
4. For a lesson produced outside a live session, a typical sequence is C0 → C (completed Board) → M (explanation) → M (follow-up) → M (summary). In a live turn that answers and edits, M precedes C in one revision. These are examples, not required lengths. Mark authored prompts with `decision_metadata.user_message_origin = authored_learning_prompt`. The optional `dialogue_kind` can indicate `explain`, `followup` or `summary`. Retain the original document references, reply anchors and source locations. Avoid invented student identities and fabricated live interactions.
5. On Board undo, mark C changes after `document_cursor_node_id` withdrawn. Keep their original facts, the intervening M nodes and the redo path. In independent-state files read the applied occurrence’s `after_state_ref` at the cursor. With no cursor, use `current_state_ref` for 3.5+ or the last applied occurrence for 3.4. Earlier versions use replay document references where present. A reordered message can retain its original reference while the current Board differs.
6. Keep referenced resources, state snapshots, range proofs and traces. Readers resolve `interactiveVisualBlock.attrs.artifactHash` and its bundled dependencies after integrity checks. A consumer may render them in its isolated viewer. A reader dragging a slider or rotating a scene creates no formal learning event.

The CLI checks package integrity, references and the structural learning order. Native OpenClass readers additionally reconstruct document actions and verify their replay proofs. Teaching quality, mathematical correctness and interaction feedback need separate review.

## Reading teacher-led lessons

[OpenClass Course 1.3](https://github.com/Qianhao-Li/openclass-course-skill/blob/v1.3.0/references/teaching.md) writes a complete M for each teacher explanation, student follow-up with its answer, and final recap. A heading in the prompt field introduces a teaching step. Play the teacher's explanation before any student follow-ups for that section. A simple section can go straight to the next explanation. Several follow-ups can share the same Board location.

| Native `assistant_source` | `decision_metadata.dialogue_kind` | How to present the pair |
| --- | --- | --- |
| `external_authored_lecture` | `explain` | Use `user_message` as a section heading. Read `assistant_message` as the teacher's explanation. |
| `external_authored_followup` | `followup` | Show the authored student question, immediately followed by the teacher's answer. |
| `external_authored_summary` | `summary` | Use the first field as a recap heading and the second as the teacher's closing explanation. |

These are optional presentation conventions. Preserve both strings, the authored prompt origin, node IDs, references and learning order during conversion. A reader that does not recognize the markers can still display the ordinary pair. Keep earlier and unmarked exchanges intact. Never infer a heading from wording, punctuation or `dialogue_kind` alone.

## Native and portable files

Use a native `.ridoc` file for [OpenClass](https://open-classes.com/) or [local Studio](https://github.com/Qianhao-Li/openclass-studio). On the website sign in, open the Projects tab of your profile and use **Upload .ridoc**. Local Studio can import the file offline after setup. Saving a local file creates no online project. Upload and public visibility are separate decisions.

Use `.agentpkg` with the [openclass.lesson profile](profile.md) for agent interchange. The converter copies original RIDOC members and adds an event index. Check `agentpkg profiles` after conversion. Keep the original RIDOC for native import. The converter does not remove private text, images, existing references or names from retained members. Review disclosure before distributing either file.

## 给课程作者和 Agent 的中文说明

课程包先按目录确定课次。进入一课后，沿当前分支的学习顺序读出课程脚本。每个节点回答“这里发生了什么”，脚本回答“学生按什么顺序遇到这些内容”。最初的板书记为 C0，板书真正变化时产生 C，一次完整问答形成 M。历史合并记录 E 需要保留。分支允许同一段开头接上不同的讲解，重排后仍保留原来的事件。

例如先建立空白板书，再写完整板书，然后按板书顺序逐项主讲。遇到误区或关键推理时，让预设学生就地追问，老师随即解答。简单项可以直接过渡，同一难点也可以连续追问。末尾由老师归纳。标有上述主讲或小结来源的 M，其首段文本是标题，后一段是老师讲述。保留两端原文与完整历史，旧课照原样读取。

对每轮讲解标清关联的板书段落。在动态演示旁写清要改变的量、保持不变的条件和预期读数。滑动时间轴属于阅读操作。要把观察结论留在历史里，可以保存一轮完整问答或一次实际板书修改。

使用本页开头的命令查看示例。默认只显示结构，指定一节课并加 `--include-text` 后才会显示正文与对话。课堂原生文件用 `.ridoc`，登录 [开放课堂](https://open-classes.com/) 后在个人主页的「项目」中选择「上传 .ridoc」，也可在本地 Studio 导入。跨 Agent 交换采用带 `openclass.lesson` 描述的 `.agentpkg`，两者的容器和入口不同。
