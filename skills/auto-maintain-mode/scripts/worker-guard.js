const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

function canonical(file, create) {
    if (typeof file !== "string" || !path.isAbsolute(file) || file !== path.resolve(file)
        || /[^\S ]/u.test(file) || file.toLowerCase().split("/").includes(".git")) return false;
    for (let part = file; part !== "/"; part = path.dirname(part)) {
        try {
            const stat = fs.lstatSync(part);
            if (stat.isSymbolicLink() || !(stat.isDirectory() || (stat.isFile() && stat.nlink === 1)))
                return false;
        } catch (err) {
            if (!create || err.code !== "ENOENT") return false;
        }
    }
    return true;
}

function inside(root, file) {
    return file === root || file.startsWith(root + "/");
}

function authorize(policy, tool, input) {
    if (!(Date.now() < Date.parse(policy.deadline))) return false;
    const { directory, phase, repo } = policy;
    const evidence = path.join(directory, "evidence");
    if (tool === "bash") {
        const name = policy.commands.find(key => input.command === "am-run " + key);
        if (!name || !/^[a-zA-Z0-9_-]+$/.test(name)) return false;
        const runner = path.resolve(directory, "../../tools/vm.py");
        input.command = "exec '" + runner.replaceAll("'", "'\"'\"'") + "' worker-command " + name;
        return true;
    }
    const file = input.path;
    if (["read", "ls", "grep"].includes(tool)) {
        return canonical(file, false) && [directory, repo, policy.workspace, path.dirname(policy.poteto),
            ...policy.inputs].some(root => inside(root, file));
    }
    if (!["write", "edit"].includes(tool) || phase === "publish" || !canonical(file, true)) return false;
    if (!inside(repo, file)) {
        return inside(path.join(evidence, "reports"), file)
            || inside(path.join(directory, "work/probes"), file);
    }
    return phase === "implement" && !fs.existsSync(path.join(evidence, "freeze"))
        && policy.paths.some(root => inside(path.join(repo, root), file));
}

module.exports = function workerGuard(pi) {
    let policy;
    pi.on("tool_call", event => {
        try {
            if (policy && authorize(policy, event.toolName, event.input)) return;
        } catch {
            return { block: true, reason: "Could not validate this operation." };
        }
        return { block: true, reason: "Outside this assignment. Report missing access to the leader." };
    });
    pi.on("before_agent_start", (_event, ctx) => {
        ctx.ui.setStatus("auto-maintain", undefined);
    });
    pi.on("session_start", (_event, ctx) => {
        policy = undefined;
        const token = process.env.AM_WORKER_POLICY;
        if (!token) return;
        const spec = JSON.parse(Buffer.from(token, "base64").toString());
        if (ctx.cwd !== spec.workspace || !(Date.now() < Date.parse(spec.deadline))) return;
        const hash = data => crypto.createHash("sha256").update(data).digest("hex");
        const id = hash(token + hash(fs.readFileSync(__filename))).slice(0, 20);
        pi.setActiveTools(["read", "ls", "grep", "write", "edit", "bash"]);
        policy = spec;
        ctx.ui.setStatus("auto-maintain", "am-" + id);
    });
};
