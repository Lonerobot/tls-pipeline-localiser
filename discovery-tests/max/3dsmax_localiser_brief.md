Task - add 3dsmax to the localiser host bootstrap

3ds Max looks for scripts across default local folders, installation directories, and custom paths defined by system environment variables. So it should be very easy to supply a folder structure to implement a 3dsmax tools pipeline. We can use the same folder categories to implement a run wrapper like with maya.

I can provide script examples at a later point (via a bundle release)

We should factor running legacy maxscript files as well as max Python scripts

Environment Variables (Pipeline / Custom Paths)

For studio pipelines or custom script repositories (supported in 3ds Max 2022.3+), you can append semicolon-delimited paths using these Autodesk Environment Variables:

• ADSK_3DSMAX_SCRIPTS_ADDON_DIR — Adds additional script directories (.ms, .mse, .py).
• ADSK_3DSMAX_STARTUPSCRIPTS_ADDON_DIR — Adds directories for scripts that run automatically when 3ds Max boots.
• ADSK_3DSMAX_MACROS_ADDON_DIR — Adds directories for MacroScripts (.mcr) that appear in the Customize User Interface menu.
• ADSK_3DSMAX_ICONS_ADDON_DIR — Adds custom icon folders used by scripts and UI buttons.
• ADSK_3DSMAX_APPDATA_DIR — Overrides the root user profile directory (ENU folder) where user scripts and macros are saved by default.
(Tip: You can use %ADSK_3DSMAX_MAJOR_VERSION% and %ADSK_3DSMAX_MINOR_VERSION% inside these paths to dynamically target specific Max releases.)

Study this -

https://help.autodesk.com/view/3DSMAX/2027/ENU/?guid=GUID-EB50FC81-2E90-4CEA-884D-A8C6DE45BC0D

We use bundles for specific versions, so version tokens won't be relevant.