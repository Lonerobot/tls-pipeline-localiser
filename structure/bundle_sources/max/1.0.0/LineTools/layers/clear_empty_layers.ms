
fn clear_Empty_Layers =
(	
	DeletedLayerCount = 0
	local deflayer = layermanager.getlayer 0
	deflayer.current = true
	for i = Layermanager.count-1 to 1 by-1 do
	(
	layer = layermanager.getLayer i
	local thislayername = layer.name
	layer.nodes &theNodes
	if thenodes.count== 0 then (LayerManager.deleteLayerbyname thislayername;DeletedLayerCount +=1)
	)
	if not DeletedLayerCount == 0 then (local nstr = if deletedlayercount == 1 then "layer" else "layers";format ("% "+nstr+" tidied up\n") DeletedLayerCount)
)

clear_Empty_Layers()

