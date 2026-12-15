try (
    local root = systemTools.getEnvVariable "TLS_PIPELINE"
    if root == undefined or root == "" then throw "TLS_PIPELINE is not set"
    python.ExecuteFile (root + "\\bootstrap\\max\\bootstrap.py")
) catch (
    format "TLS pipeline: failed to start 3ds Max bootstrap: %\n" (getCurrentException())
)
