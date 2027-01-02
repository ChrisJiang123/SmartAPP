"""简体中文。"""

from decimal import Decimal

NDVI_CLASSES = ("有效", "仅红光无效", "仅近红外无效", "两波段均无效", "分母为零", "分母不稳定")
CHANGE_DIRECTION_ONLY = "当前按绝对差同时统计增加和减少，不能只算“{term}”。"
CHANGE_INVALID_INCLUDED = "变化面积只统计两期共同有效的像元，“{term}”单独列出。"
BUFFER_SURFACE = "当前缓冲区计算使用投影平面面积，无法按“{term}”量算。"
BUFFER_REQUIRE_AREAS = "当前结果同时列出覆盖面积和未覆盖面积，不能按“{term}”省去其中一项。"
JSON_ROLES = {True: "地块", False: "点位", None: "图层"}
JSON_REPEAT = "{role}文件 {name} 的同一对象内有重复字段，无法确定该使用哪个值。请核对原文件后重新导入。"
FEATURE_ERROR = "{name} 第 {position} 个要素。{reason}"
FACE_EMPTY = "面为空或缺少坐标，请检查原始图层。"
FACE_PART = "第 {part} 部分的"
FACE_HOLE = "第 {hole} 个内环"
FACE_OUTER = "外环"
RING_EMPTY = "为空，请核对边界。"
RING_SHORT = "至少需要 4 个位置，包括闭合点。"
RING_OPEN = "没有闭合，请核对首尾位置。"
RING_VERTEX = "的第 {vertex} 个位置"
VERTEX_DIM = "坐标维度不符，需要二维坐标，东向在前。"
VERTEX_AXES = ("东向", "北向")
VERTEX_TYPE = "的{axis}坐标不是数值。"
VERTEX_NONFINITE = "的{axis}坐标为非有限数值。"
VERTEX_OVERFLOW = "的{axis}坐标超出可读取的数值范围。"
GEOMETRY_MISSING = "缺少 geometry 字段，请从原图层重新导出位置信息。"
GEOMETRY_NULL = "这是空几何，请检查原图层中该要素的位置或边界。"
GEOMETRY_OBJECT = "几何记录格式有误，请检查原文件中的 geometry 字段。"
GEOMETRY_KIND = "缺少几何类型，请检查原图层中的点、线或面。"
GEOMETRY_UNSUPPORTED = "暂不支持这种几何类型，请将点、线或面分别导出后再试。"
GEOMETRY_COORDS = "缺少坐标，请检查原图层中该要素的位置。"
GEOMETRY_POINT = "该点"
GEOMETRY_POSITION = "第 {vertex} 个位置"
FACE_BATCHED = "本次按每段最多 {block} 个位置核对，位置编号从该环起点算起。"
FACE_MEMORY = "构建此面预计还需 {needed:,} 字节内存，当前可用 {free:,} 字节，请释放内存后重试。"
FACE_MEMORY_UNKNOWN = "无法获取可用内存，本次未构建此面。"
FACE_INVALID = "面边界无效，请检查边界相交或重叠的位置。"
FACE_PROBLEMS = {
    "Self-intersection": "面边界自相交，请检查交叉处。",
    "Ring Self-intersection": "同一条环线自相交，请检查环线。",
    "Hole lies outside shell": "内环位于外环外部，请检查所属面。",
    "Holes are nested": "内环彼此嵌套，请检查孔洞的位置。",
    "Nested shells": "外环彼此嵌套，请检查各部分的范围。",
    "Too few points in geometry component": "边界的有效位置过少，请检查重复点。",
    "Interior is disconnected": "面的内部不连通，请核对边界。",
}
CONTACT_RULE = "共边或共点可以计算，微小的重叠也需要核对。"
OVERLAP_POSITION = "{name} 第 {first} 个要素与第 {second} 个要素的内部重叠。" + CONTACT_RULE
OVERLAP_PACKAGE = "{name} 按主键顺序，第 {first} 行与第 {second} 行的内部重叠。" + CONTACT_RULE
OVERLAP_UNKNOWN_PACKAGE = "{name} 按主键顺序，无法核对第 {first}、{second} 行的相交关系，请检查边界。"
OVERLAP_BUILD = "{name} 无法核对地块之间的相交关系。请检查图层的几何数据后重试。"
OVERLAP_QUERY = "{name} 无法核对第 {first} 个地块与其他地块的相交关系，请检查边界。"
OVERLAP_QUERY_PACKAGE = "{name} 按主键顺序，无法核对第 {first} 行与其他地块的相交关系，请检查边界。"
OVERLAP_UNKNOWN = "{name} 无法核对第 {first}、{second} 个地块的相交关系，请检查边界。"
PARCEL_STEPS = ["读取地块边界", "核对编号、坐标和重叠", "整理检查范围"]
PARCEL_CHECK_NAME = "地块检查"
PARCEL_CHECK_DESCRIPTION = "读取选定图层，检查编号、边界、坐标和地块间重叠，不创建成果版本。"
PARCEL_CHECKED = "已核对 {count} 个地块的边界和编号，未发现内部重叠。坐标系为 EPSG:{code}。"
PARCEL_EXAMPLE = "地块的编号和边界与归档示例一致，本次结果仅供演示。"
NDVI_EXAMPLE = "四个波段与归档植被指数示例一致，红光为第 3 层，近红外为第 4 层。本次结果仅供演示。"
SCENE_EXAMPLE_SHORT = "含示例影像，仅供演示。"
ZONAL_EXAMPLE_SHORT = "含示例影像和地块，仅供演示。"


def change_example(roles: dict[str, str], parcels: bool) -> str:
    period = {"before": "前期", "after": "后期"}
    bands = {"blue": "蓝光", "green": "绿光", "red": "红光", "nir": "近红外"}
    parts = []
    for key, label in period.items():
        if key not in roles:
            continue
        source = roles[key]
        if source in period:
            parts.append(f"本次{label}对应归档{period[source]}示例影像")
        else:
            parts.append(f"本次{label}所选波段与归档植被指数示例的{bands[source]}波段一致")
    text = "，".join(parts) + "，仅供演示。" if parts else ""
    return text + (PARCEL_EXAMPLE if parcels else "")


PARCEL_EXAMPLE_SHORT = "地块与示例一致，仅供演示。"
VECTOR_EXAMPLE_SHORT = "地块和目标点与示例一致，仅供演示。"
SITE_EXAMPLE = "目标点的编号和坐标与归档示例一致，本次结果仅供演示。"
SITE_EXAMPLE_SHORT = "目标点与示例一致，仅供演示。"
ID_SOURCE = "{name} 有 {count} 个要素未填写 id，使用 {field} 作为编号。请核对该列能否长期标识同一要素。"
ID_GENERATED = "{name} 有 {count} 个要素缺少编号，已按原文件顺序临时编号。调整要素顺序会改变编号。"
ID_CONFLICT = "{name} 第 {first} 个要素和第 {second} 个要素的编号相同。"
ID_POSITION = "第 {position} 个要素使用了顺序编号。"
ZONAL_ID = "{name} 第 {position} 个要素缺少地块编号，请在原始图层中指定唯一编号。"
ID_STRIPPED = "{name} 有 {count} 个编号去除了首尾空白，原文件未改动。"
CHECK_SOURCE = "本次按源 EPSG:{source} 检查。"
CHECK_CALCULATION = "本次按源 EPSG:{source} 和计算投影 EPSG:{epsg} 检查。"
CHECK_VECTOR_ONLY = (
    "带源投影声明的预检支持 GeoJSON、SHP、CSV 点表和 GeoPackage 地块。请单独检查影像或测量点对表。"
)
GPKG_VECTOR_INSPECTED = "已核对 {layers} 个图层中的 {count} 个要素，未发现常见的坐标、编号或边界问题。"
INSPECTED = "检查了 {layers} 份数据，共 {count} 个要素，未发现常见的坐标、属性或边界问题。"
PROBLEMS = "查出 {count} 类问题，详情见检查记录。"
LAYER = " · {count} 个要素 · {kinds} · EPSG:{code} · 范围 {bounds}"
RESET = "已撤销第一版。可以说“重做”恢复。"
SHP_UNKNOWN = "无法识别的编码"
SHP_OVERRIDE = "{name} 的 CPG 标注为{label}，本次按指定的 {codec} 读取。请核对中文属性。"
ENCODED = "{name} 的属性按 {codec} 读取。"
PICK_CODEC = "{name} 有多种读法，选错会让文字显示为乱码。请选文字正确的一项，原文件不会改变。"
UTM_TITLE = "WGS 84 UTM {zone} 点表"
UTM_ANSWER = "已列出 {count} 个点的{target}（EPSG:{code}），最大往返差为 {error:.6g} 毫米。"
UTM_OPTION = "EPSG:{code}"
UTM_INVERSE = "UTM 反算为 WGS 84 经纬度"
UTM_ASK = "全部点位都在 {label} 的适用范围内。使用 EPSG:{epsg} 吗？"
UTM_MISSING = "无法确定唯一的适用带。请核对所有点的位置，再指定 UTM 带号和南北半球，或查看经纬度。"
UTM_CONFLICT = "指定的带号与点位范围不符。请核对 UTM 带号和南北半球，或查看经纬度。"
WEB_TITLE = "Web 墨卡托点表"
WGS_TITLE = "WGS 84 经纬度点表"
WEB_ANSWER = "已将 {count} 个点转为{target}，最大往返差为 {error:.6g} 毫米。"
WEB_NOTE = "Web 墨卡托仅用于显示，不能直接用图上距离或面积代替实地测量。"
GEO_TITLE = "经纬度点表"
GEO_PATH = "从 EPSG:{source} 转到 EPSG:{target}，经度在前，纬度在后，单位为度。"
GEOGRAPHIC = "已将 {count} 个点转换为 CGCS2000 经纬度。最大往返差 {error:.6g} 毫米，仅反映计算误差。"
ALREADY_GEO = "原始数据已是 CGCS2000 经纬度，已按经度、纬度顺序列出 {count} 个点。"
ASK_MERIDIAN = (
    "全部点位都在第 {zone} 带范围内。要用中央经线 {meridian}° 吗？也可以直接告诉我其他中央经线。"
)
ASK_BAND_EDGE = (
    "点位接近带界、跨带或超出登记范围，无法确定同一个三度带。请核对后告诉我中央经线，或改用经纬度。"
)
ASK_CRS = "需要经纬度还是三度带坐标？也可以直接说“换带到六度带”或指定 EPSG 编号。"
CRS_CHOICES = ["CGCS2000 经纬度", "CGCS2000 三度带"]
BAND_OPTION = "中央经线 {meridian}°"
CUSTOM_TITLE = "自定义三度带坐标"
CUSTOM_DESCRIPTION = "按指定中央经线和东、北加常数投影 CGCS2000 点表，保留 WKT2 定义。"
CUSTOM_ANSWER = "已转换 {count} 个点，中央经线 {central}°，东加常数 {false_east} 米，北加常数 {false_north} 米。最大往返差 {error:.4f} 毫米。"
CUSTOM_SURFACE_SHORT = (
    "按纬度 {gaussian_latitude}° 的高斯平均曲率半径和椭球高 {gaussian_height} 米近似设置比例。"
)
CUSTOM_SURFACE = "原始 EPSG:{source}。抵偿面椭球高 {height} 米，代表纬度 {latitude}° 的高斯平均曲率半径为 {radius} 米，以 1 + 椭球高 / 半径近似设置中央经线比例因子 {scale}。未进行高程基准转换，不能代表全区变形。"
CUSTOM_SCALE_SHORT = "采用指定比例因子 {factor}。"
CUSTOM_SCALE = "原始 EPSG:{source}。自定义三度带，中央经线比例因子采用指定值 {factor}，未根据高程推算。"
CUSTOM_PATH = "原始 EPSG:{source}。目标为 CGCS2000 自定义三度带。原点纬度与比例因子沿用 EPSG:4547 的定义，未作抵偿面改正。"
STRIP_ADVICE_TITLE = "分带建议"
STRIP_ADVICE_DESCRIPTION = "按全部点位和适用范围给出候选中央经线。默认使用三度带，也可指定六度带。"
ASK_SIX_CANDIDATE = (
    "全部点位都在六度带的第 {zone} 带范围内。要用中央经线 {meridian}° 吗？也可以直接告诉我其他中央经线。"
)
ASK_SIX_EDGE = (
    "点位在带界、跨带或超出登记范围，无法确定同一个六度带。请核对后告诉我中央经线，或改用经纬度。"
)
SIX_TITLE = "六度带坐标"
STRIP_DESCRIPTION = "将 CGCS2000 点坐标转换到指定三度带或六度带。未指定带宽时用三度带。"
SIX_DEFAULT = "未指定带号，按六度带命令默认不加带号。"
PROJECTED_SIX = "已将 {count} 个点转成 CGCS2000 六度带，中央经线 {meridian}°，{prefix}。最大往返差 {error:.6g} 毫米，仅反映计算误差。"
PROJECTION_TITLE = "三度带坐标"
CRS_PATH = "从 EPSG:{source} 转到 EPSG:{target}，东坐标在前，北坐标在后，单位为米。"
ROUNDTRIP_NOTE = "往返差只反映数值计算，不代表实测精度。"
PROJECTED = "已将 {count} 个点转成 CGCS2000 三度带，中央经线 {meridian}°，{prefix}。最大往返差 {error:.6g} 毫米，仅反映计算误差。"
WEB_SOURCE_AREA = "{name} 的东坐标超出 EPSG:{code} 的源投影适用区域。请核对原始坐标、单位和投影编号。"
WEB_CALCULATION_AREA = "{name} 的东坐标超出 EPSG:{code} 的计算投影适用区域。请核对图层位置和坐标单位。"
PACIFIC_EDGES = (
    "{name} 从 EPSG:{code} 转到 EPSG:{target} 时，180° 经线两侧的顶点会被错误连线。"
    "请核对线和面在经线两侧的连接方式，按实际边界拆分或改用能连续表示整块区域的投影。"
)
MERCATOR_EASTING = (
    "{name} 的东坐标超出 EPSG:{code} 的范围，未折回到其他位置。请核对投影编号、坐标顺序和单位。"
)
MERCATOR_SOURCE = "{name} 超出原数据坐标系 EPSG:{code} 的适用范围。请核对图层位置、投影编号和单位。"
MERCATOR_TARGET = (
    "{name} 从 EPSG:{code} 转换后超出计算投影 EPSG:{target} 的适用范围。请核对图层位置和计算投影。"
)
LAYER_AREA = "{name} 的范围与原数据坐标系 EPSG:{code} 的适用范围不符。请核对原始编号、带号和坐标顺序。"
LAYER_SOURCE_CONFLICT = (
    "{name} 的坐标系记录为 EPSG:{actual}，与指定的源 EPSG:{source} 不一致。请核对文件和原始编号。"
)
LAYER_TARGET_AREA = "{name} 从 EPSG:{code} 转换后的范围与计算投影 EPSG:{target} 的适用范围不符。请核对计算投影的带号和图层位置。"
LAYER_ZONE = "{name} 声明为 EPSG:{code}，东坐标应以带号 {zone} 开头。请核对数据来源，未改动原件。"
LAYER_NO_ZONE = "{name} 声明为 EPSG:{code}，东坐标应省略带号。请核对数据来源，未改动原件。"
PREFIX = "加带号"
NO_PREFIX = "不加带号"
PROJECT_STEPS = ["读取并核对坐标和投影带", "建立投影转换", "转换坐标并反算核对", "保存点表"]
SITE_COLUMNS = {
    "site_key": "{name} 的哪一列是点号？",
    "site_east": "{name} 的哪一列是东坐标或经度？",
    "site_north": "{name} 的哪一列是北坐标或纬度？",
}
SITE_OPTION = "选择列“{field}”"
CSV_AXIS = "{name} 使用 X、Y 两列。哪一列是东坐标或经度？"
CSV_AXIS_OPTIONS = {"EN": "X 是东坐标，Y 是北坐标", "NE": "X 是北坐标，Y 是东坐标"}
CSV_SOURCE = "{name} 没有标注原始坐标系。请按原始资料填写 EPSG 编号。"
CSV_DETAIL = "第 {line} 行，{reason}"
CSV_WIDE = "文件头标明编码为 {encoding}。请在原软件中另存一份 UTF-8 编码的 CSV 再拖入。"
CSV_BOM_CONFLICT = "文件带有 UTF-8 标记，与所选的 {encoding} 编码不符。请核对原件后按 UTF-8 重新导入。"
CSV_BOM_INVALID = "文件带有 UTF-8 标记，但内容无法按该编码无损读取。请从原始数据重新导出。"
CSV_NUL = (
    "文件中含有空字节，无法按当前支持的编码读取。请核对原件是否为文本表格，另存一份 UTF-8 编码的 CSV。"
)
CSV_LOSS = "按当前编码读到了替换字符，点号或文字可能已丢失。请从原始数据重新导出一份 UTF-8 编码的 CSV。"
CSV_CODEC_INVALID = "文件无法按所选的 {encoding} 编码无损读取。请核对原始编码或另存为 UTF-8 编码的 CSV。"
CSV_ALTERNATE_READING = "{other} 也能读取这份文件，但文字不同。请核对所选编码下的点号和中文。"
CSV_IGNORED = "另有 {count} 列未用于坐标计算，原表已保留。"
CSV_LOAD = (
    "{name} 按 {encoding} 读取，使用 EPSG:{code}。点号列为 {key}，东、北方向分别使用 {east}、{north}。"
)
CSV_ISSUES = {
    "length": "超过点表单行长度限制。",
    "quote": "引号不配对，请检查分隔符。",
}
CSV_SAMPLE_IDS = "点号 {ids}"
CSV_FIRST_ERROR = "共发现 {total} 条错误记录，未导入任何行。{first}"
CSV_ROWS_TOTAL = "共发现 {total} 条错误记录，以下仅列出前 {shown} 条。"
BRANCH_SUMMARY = "本次对话共有 {total} 个版本。可以打开任一版查看，或说“查看第 1 版来源”核对原件。"
BRANCH_EMPTY = "这次对话还没有生成版本。"
LINEAGE = "第 {number} 版来自 {files} 份输入，经过 {count} 次操作。已核对项目内保存的原始数据。"
AUDIT_NAME = "核对对话数据"
AUDIT_DESCRIPTION = "只读核对本次对话各个版本、原始附件及存储的影像和地块文件，包括已撤销的版本。"
AUDIT_STEPS = ["读取对话版本", "核对已存数据和参数来源", "核对撤销和重做记录"]
PACIFIC_PREVIEW = "第 {version} 版在 180° 经线附近有错误连线，已隐藏地图和表格。请核对原件和投影后重算。"
PACIFIC_QUERY = (
    "第 {version} 版在 180° 经线附近存在错误连线，地块位置和统计需要复核。请先核对投影和原文件后重算。"
)
AUDIT_PACIFIC_REVIEW = "旧版投影在 180° 经线附近可能错误连线，请复核原件后重算。"
AUDIT_PACIFIC_MIXED = "旧版投影在 180° 经线附近可能错误连线，{other}也需复核。"
AUDIT_PACIFIC_DETAIL = "第 {version} 版在 180° 经线两侧的连线可能有误，请复核投影、距离和面积。"
AUDIT_PACIFIC_OTHERS = {(True, False): "影像", (False, True): "距离", (True, True): "影像和距离"}
AUDIT_RADIUS_REVIEW = "部分旧版距离需复核，请核对后重新指定距离。"
AUDIT_MIXED_REVIEW = "旧版影像和距离都需要复核，请核对原件和参数后重新计算。"
AUDIT_RADIUS_DETAIL = "第 {version} 版的计算距离与原话不一致，舍入可能影响地块选择或覆盖范围。"
AUDIT_IMAGE_REVIEW = "部分旧版影像需复核，请核对原件后重新计算。"
AUDIT_IMAGE_SUMMARY = "已核对本次对话的 {versions} 个版本，已存文件与记录的摘要一致。"
AUDIT_IMAGE_DETAIL = "第 {version} 版的{source}{reason}。"
AUDIT_IMAGE_SOURCES = {
    "image": "影像",
    "before": "前期影像",
    "after": "后期影像",
    "batch": "影像批次",
    "pair": "两期影像",
}
AUDIT_IMAGE_REASONS = {
    "input_threshold": "所用阈值与原话中的数值不同，可能影响变化面积，请核对阈值后重算",
    "nodata": "无数据值标记无法确认，真实的零值可能被当作空白",
    "grid": "定位信息无法确认，请核对投影、像元大小和定位点",
    "inputs": "与处理记录不符，请核对原件和选用的波段",
    "scale": "第 {band} 层的原始比例不同，请核对标定后再比较",
    "offset": "第 {band} 层的原始偏移不同，请核对标定后再比较",
    "calibration": "第 {band} 层的比例或偏移无法可靠读取，请核对原影像的标定",
    "threshold": "第 {band} 层按原始比例换算后，是否达到阈值的判断与旧算法不一致，请核对从左上角数第 {row} 行、第 {column} 列",
    "difference": "第 {band} 层相减时会失去精度，请核对从左上角数第 {row} 行、第 {column} 列的整数差值",
    "memory": "未能分配足够内存来复核整数差值，请释放内存后重试",
    "memory_read": "因可用内存不足未能读完选定波段，请释放内存后重试",
    "integer": "第 {band} 层有整数在读入时会损失精度，请用原件复核对应结果",
    "read": "无法读取，请核对原件格式",
}
AUDIT_SUMMARY = "已核对本次对话的 {versions} 个版本、{batches} 批共 {files} 份输入文件。"
AUDIT_PACKAGES = "，另核对了 {total} 条压缩包记录的版本和数量，下载时复核文件摘要。"
AUDIT_EXPORTS = "已存的 {rasters} 份影像或影像包、{vectors} 份地块文件与记录的摘要一致。"
AUDIT_LEGACY = "其中 {legacy} 个早期版本缺少操作或参数来源记录，无法完整追溯。"
SITE = r"消防站|道路|水源|医院|学校|车站|水井|站点|村道|河流|水渠|商店|公园|小区"
WATER_SITE = "水源"
NEAR_DESCRIPTION = "按地块到参照地物的最近距离筛选地块，含边界，统计整块平面面积。"
PARCELS_TITLE = "按编号核对图上的地块"
PARCEL_UNIT_NOTE = "这次按{unit}回答，原始明细仍用平方米。"
PARCEL_ID_SHP = (
    "第 {version} 版的地块“{id}”对应第 {position} 个文件“{name}”的第 {feature} 条记录，"
    "编号取自配套属性表“{attributes[name]}”的字段 {field}。"
)
PARCEL_ID_PACKAGE = (
    "第 {version} 版的地块“{id}”取自第 {position} 个文件“{name}”的“{layer}”图层，"
    "编号字段为“{field}”，按主键“{orderBy}”升序排列，它在第 {feature} 行。"
)
PARCEL_ID_LOCATION = "第 {version} 版的地块“{id}”对应第 {position} 个文件“{name}”的第 {feature} 个要素"
PARCEL_ID_ZONE = PARCEL_ID_LOCATION + "，编号取自 GeoJSON 字段 {field}。"
PARCEL_ID_FIELD = PARCEL_ID_LOCATION + "，编号取自字段 {field}。"
PARCEL_ID_GENERATED = PARCEL_ID_LOCATION + "，原文件中这个要素没有编号。"
PARCEL_ID_TEMPORARY = "这是按原文件要素顺序生成的临时编号。调整顺序后，编号可能改变。"
PARCEL_ID_TRIMMED = "读取编号时去除了首尾空白，原文件未改动。"
PARCELS_DESCRIPTION = (
    "可核对周边查询、缓冲区或两期影像分区结果中单个 GeoJSON、GeoPackage 或 Shapefile 地块的编号来源和要素顺序（从 1 起）。"
    "两期影像分区结果支持按地块核对像元总数、变化率、有效像元占比及有效、无效、变化、增加、减少和未变像元数。无效像元分为仅前期、仅后期和两期都无效三种。没有有效像元时各变化类别缺测，在影像内未分得像元时总数为零，分类数缺测。影像外不报总数。"
    "查询缓冲区单块地的覆盖率时按原始覆盖面积除以整块面积，返回百分数。"
    "可指定单块地的整块、覆盖或未覆盖面积的显示单位，不修改当前地图。"
    "按原编号检查地块查询、缓冲区明细或两期影像分区统计。明细中的距离以米计，面积以平方米计。"
    "询问最近距离时附上两端的投影东、北坐标、并列地物数和所选地物在参照图层中的顺序（从 1 起）。"
)
PARCEL_CHANGE = "第 {version} 版的地块“{id}”{detail}"
_ZONE_REASON = {
    "no_valid": "没有有效像元，无法计算",
    "shared_only": "只有边界上的像元中心，已归入相邻地块。无法单独计算",
    "no_center": "在影像内没有像元中心，无法计算",
    "outside_grid": "位于影像范围外，无法计算",
}
ZONE_STATUS = {key: reason + "变化面积。" for key, reason in _ZONE_REASON.items()}


def zone_count(status: str, field: str, count: int | None, *, valid: int) -> str:
    if field == "assigned_count":
        if status == "outside_grid":
            return "位于影像范围外，无法统计像元总数。"
        if status == "shared_only":
            return "只有边界上的像元中心，已归入相邻地块，本地块分得 0 个像元。"
        if status == "no_center":
            return "在影像内没有像元中心，分得 0 个像元。"
        return f"按中心位置分得 {count} 个像元，其中 {valid} 个有效。"
    label = {
        "change_count": "变化像元",
        "valid_count": "有效像元",
        "increase_count": "增加像元",
        "decrease_count": "减少像元",
        "stable_count": "未变像元",
        "invalid_count": "无效像元",
        "before_only_invalid_count": "仅前期无效的像元",
        "after_only_invalid_count": "仅后期无效的像元",
        "both_invalid_count": "两期都无效的像元",
    }[field]
    if count is None:
        return _ZONE_REASON[status] + label + "数。"
    if field == "invalid_count":
        return f"有 {count} 个{label}，两期都无效的只计一次。"
    return f"有 {count} 个{label}。"


def zone_rate(status: str, field: str, numerator: int, denominator: int, percent: float | None) -> str:
    change = field == "change_percent"
    label = "变化率" if change else "有效像元占比"
    if percent is None:
        return _ZONE_REASON[status] + label + "。"
    if 0 < numerator < denominator and percent == 0:
        rate = "小于 0.000001%"
    elif 0 < numerator < denominator and percent == 100:
        rate = "大于 99.999999%"
    else:
        rate = f"为 {percent:.6f}".rstrip("0").rstrip(".") + "%"
    if change:
        return f"有 {denominator} 个有效像元，其中 {numerator} 个发生变化，变化率{rate}。"
    return f"分得 {denominator} 个像元，其中 {numerator} 个有效，有效像元占比{rate}。"


ZONE_CHANGE = "有 {valid} 个有效像元，其中 {changed} 个发生变化，变化面积为 {area} 平方米。"
ZONE_PARTIAL = "影像只覆盖了部分地块。"
ZONE_ID_OUTSIDE = "这块地在影像范围外，图上没有轮廓。"
ZONE_TABLE_ONLY = "这版仅能核对明细。"
PARCELS_STEPS = ["核对成果版本", "匹配地块编号", "对照地图与明细"]
PARCEL_TIE = "有 {count} 个参照地物并列最近，本次取其中在图层中排最前的一个。"
PARCEL_AREA_NAMES = {"area": "整块面积", "covered": "覆盖面积", "remaining": "未覆盖面积"}
PARCEL_CONVERTED = "第 {version} 版的地块“{id}”{field}约为 {value} {unit}。"
PARCEL_ZERO = "第 {version} 版的地块“{id}”{field}为 0 {unit}。"
PARCEL_RATE = "第 {version} 版的地块“{id}”缓冲区覆盖率为 {value}%。"
PARCEL_PARTIAL_RATE = (
    "第 {version} 版的地块“{id}”缓冲区覆盖率约为 {value}%。按这块地的整块面积计算，仍有部分未覆盖。"
)
PARCEL_MEASUREMENTS = {
    "area": "第 {version} 版的地块“{id}”整块面积为 {area} 平方米。",
    "covered": "第 {version} 版的地块“{id}”覆盖面积为 {covered} 平方米。",
    "remaining": "第 {version} 版的地块“{id}”未覆盖面积为 {remaining} 平方米。",
    "distance": "第 {version} 版的地块“{id}”到本次查询对象的最近距离为 {distance} 米。",
}
PARCEL_TO_SITE = "第 {version} 版的地块“{id}”到{site_label}的最近距离为 {distance} 米。"
PARCEL_HIT = "第 {version} 版的地块“{id}”已入选，距离为 {distance} 米，整块面积为 {area} 平方米。"
PARCEL_MISS = "第 {version} 版的地块“{id}”在图上，未入选本次查询。"
PARCEL_COVERAGE = (
    "第 {version} 版的地块“{id}”覆盖面积为 {covered} 平方米，未覆盖面积为 {remaining} 平方米。"
)
PARCEL_EXCLUDED = "第 {version} 版的地块“{id}”在图上，本次缓冲区明细没有列入这块地。"
POINTS_TITLE = "查看成果中的测点"
POINTS_DESCRIPTION = "统计指定版本的测点，按原始点号定位、查一项坐标或残差，也可查检查点逐点残差的最大值。点号保留前导零。"
POINTS_STEPS = ["核对成果版本", "读取测点记录", "核对查询结果"]
POINT_COUNT = "第 {version} 版共有 {count} 个测点。"
POINT_POSITION = "第 {version} 版的测点“{id}”位于东坐标 {east} 米、北坐标 {north} 米（{basis}）。"
POINT_DEGREES = "第 {version} 版的测点“{id}”位于经度 {east}°、纬度 {north}°（{basis}）。"
POINT_LOCAL = "自定义投影"


def point_coordinate(version: int, label: str, basis: str, source: bool, axis: str, value: float) -> str:
    name = {"east": "东坐标", "north": "北坐标", "longitude": "经度", "latitude": "纬度"}[axis]
    unit = " 米" if axis in ("east", "north") else "°"
    point = "源点" if source else "测点"
    return f"第 {version} 版{point}“{label}”的{name}是 {value}{unit}（{basis}）。"


def point_residual(version: int, label: str, role: str, field: str, value: float) -> str:
    name = {
        "deltaE": "东残差",
        "deltaN": "北残差",
        "deltaH": "高差残差",
        "horizontal": "平面残差",
        "spatial": "地心残差长度",
    }[field]
    sign = "（预测值减参考值）" if field in ("deltaE", "deltaN", "deltaH") else ""
    return f"第 {version} 版{SURVEY_POINT_KIND[role]}“{label}”的{name}为 {value} 米{sign}。"


PEAK_NAMES = {"horizontal": "平面残差", "height": "高程残差绝对值", "spatial": "地心残差长度"}


def survey_peak(
    version: int, metric: str, magnitude: float, count: int, ids: list[str], value: float | None = None
) -> str:
    def metres(number: float) -> str:
        return f"{int(number) if number == int(number) else number} 米"

    prefix = f"第 {version} 版逐点表中，"
    label = PEAK_NAMES[metric]
    if count == 1:
        answer = prefix + f"检查点“{ids[0]}”的{label}最大，为 {metres(magnitude)}。"
        if metric == "height" and value is not None:
            answer += f"高程残差为 {metres(value)}（预测值减参考值）。"
        return answer
    names = "、".join(f"“{item}”" for item in ids)
    shown = f"表中前 {len(ids)} 个并列点为" if count > len(ids) else "并列点为"
    return prefix + f"{count} 个检查点的{label}并列最大，均为 {metres(magnitude)}。{shown}{names}。"


LINEAGE_STEPS = ["读取版本记录", "核对原始数据", "整理成果来源"]
NDVI_STEPS = ["读取影像", "核对坐标与波段", "定标并计算植被指数", "保存影像"]
NDVI_REVIEWED = "文件标注为红光第 {red_band} 层、近红外第 {nir_band} 层。按你核对后的说明，本次使用红光第 {red} 层、近红外第 {nir} 层。"
NDVI_REVIEWED_SHORT = "本次使用你核对的层号，与文件标注不同，详见计算过程。"
NDVI_COMPLETE = "已计算 {valid:,} 个像元的 NDVI，均值 {mean:.6g}。"
NDVI_SUMMARY = "已计算 {valid} 个有效像元的 NDVI，均值 {mean:.6g}。{invalid} 个像元不参与统计。"
NDVI_REVIEW = "有定标或数值范围提示，请展开计算过程核对。"
NDVI_CODES = "按指定的 B04 和 B08 查询文件内的层号，分别作为红光和近红外。"
NDVI_MIXED = "红光第 {red_band} 层，依据为{red}。近红外第 {nir_band} 层，依据为{nir}。"
NDVI_NOTE = "红光第 {red_band} 层，近红外第 {nir_band} 层，依据为{origin}。"
NDVI_DEFAULT = "影像缺少部分定标信息，已按缺省缩放 1、偏移 0 计算，请按产品说明核对。"
NDVI_UNIT = "影像未声明单位，需核对两个波段是否为可比反射率。"
NDVI_OUTSIDE = "有 {count} 个指数值超出 −1 到 1，未修改原值，请复核定标。"
LIVE_IDENTITY = "版本编号与保存记录有冲突，已按项目目录显示。请核对备份。"
LIVE_UNAVAILABLE = "这版结果与保存记录不符，已隐藏。可以说“撤销”返回上一版，或核对项目备份。"
PREVIEW_COMPARE = "未能核对上一版，已关闭本次对比。请检查项目备份。"
NDVI_PREVIEW = "预览色带仅显示 −1 至 1 的范围。导出的浮点影像保留原网格及有效数值。"
RASTER_SAMPLE = (
    "地图按像元中心抽样为 {w} × {h}，小范围细节可能看不见。"
    "统计和导出使用原图的 {width} × {height} 个像元。"
)
RASTER_ROUNDED_SHARE = "部分像元占比舍入后显示为 0% 或 100%。请按该类像元数和全图像元总数核对。"
CLASS_ROUNDING = "变化分类表沿用原有的六位小数舍入规则，个别面积末位可能与有效性分区表不同。总变化面积按未舍入的像元面积计算。"
RASTER_SMALL_AREA = (
    "分类面积保留六位小数，有像元的类别舍入后可能为零。请用像元数乘以每个像元的面积 {area} 平方米复核。"
)
RASTER_SAMPLE_EMPTY = "预览没有抽到有效像元，原图仍有有效数据。请查看导出的影像。"
RASTER_SAMPLE_STABLE = "预览没有抽到变化像元，原图仍有变化。请查看导出的分类图。"
ZIP_UNORDERED = "仅列出各幅影像，未指定前后期。"
SUMMARY_STEPS = ["按文件类型归组", "核对图层、范围和需补充的信息"]
SUMMARY_COUNT = "读到 {count} 组数据。"
SUMMARY_PROBLEMS = "其中 {count} 组需要核对。"
SUMMARY_DETAILS = "展开检查过程可查看每组的文件名和摘要。"
SUMMARY_ITEM = "{name} · {summary}"
INSPECT_STEPS = ["读取图层和空间参考", "检查坐标、几何与属性"]
ORIGIN_METRIC = "根据输入图层的坐标系和范围选取米制计算投影。"
ORIGIN_UNIT = "距离统一换算为米，原始单位见半径引文。"
GIS_DEFAULTS: dict[str, tuple[str | bool, str]] = {
    "side": ("all", "未限定方向，检查全部地块。"),
    "shared_crs": (False, "未要求原始与计算坐标系共用一个声明。"),
    "export_coverage": (False, "未要求单独导出覆盖面。"),
    "export_uncovered": (False, "未要求单独导出未覆盖面。"),
}
ORIGIN_TITLE = "使用命令的默认标题。"
ORIGIN_POINT_LAYER = "读取原始点图层的坐标系声明。"
ORIGIN_PREFIX = "未指定带号，按三度带命令默认不加带号。"
ORIGIN_ATTACHED = "从输入文件的随附声明读取。"
ORIGIN_LEGACY = "旧版本未记录此参数的来源。"
ZONAL_GPKG = "地块坐标系来自 GeoPackage 所选图层的空间参考记录，已核对 EPSG:{code} 定义。"
ZONAL_PRJ = "地块坐标系取自同名 PRJ 文件，使用 EPSG:{code}。"
ZONAL_NO_CRS = "{name} 未标注坐标系，本次按指定的地块源 EPSG:{code} 读取。请核对原始资料。"
ZONAL_ROLE = "这个编号指的是影像还是地块？请查一下地块的原始资料，回复“地块源 EPSG”加编号。"
ZONAL_SOURCE = "地块的源坐标系是什么？请按原始资料补充地块的 EPSG 编号。"
ZONAL_PARTIAL = (
    "影像仅覆盖 {count} 个地块的部分面积，覆盖率按投影面积统计。请勿将观测结果外推到未覆盖的区域。"
)
ZONAL_UNOBSERVED = (
    "没有有效观测的地块，变化面积和变化率留空，请勿按零变化处理。有效且未变化的地块记为零。"
)
ZONAL_CAUSES = {
    "outside_grid": "地块在影像外，请核对数据范围和投影",
    "no_center": "地块内没有像元中心，请核对影像分辨率",
    "no_valid": "地块内没有两期都有效的像元，请核对空值和掩膜",
    "shared_only": "地块内的像元中心都在共用边界上，已按编号归入相邻地块",
}
ZONAL_CAUSE_COUNT = "{count} 个{detail}。"
ZONAL_RULE = "按像元中心归属，边界共享 {shared} 个，按编号排序归入首个地块。面积按像元计，不做边缘加权。图中仅描绘影像范围内的地块。"
ZONAL_SUMMARY = (
    "地块内共有 {changed} 个变化像元，{unobserved} 个地块缺少有效观测。分地块明细已收入导出包。"
)
CHANGE_STEPS = [
    "按添加顺序读取前后两期影像",
    "核对网格与波段标定",
    "逐块比较有效像元",
    "生成变化图和统计表",
]
CHANGE_ORDER = "前期为 {before}，后期为 {after}。按添加顺序计算后期减前期。第 {band} 层，绝对差达到 {threshold} 计入变化。"
PAIR_PARCEL_SUMMARY = "两期网格一致{band_info}，已检查 {parcelCount} 个地块，地块源坐标系为 EPSG:{source}。影像为 EPSG:{crs}，{width} 列 × {height} 行。未读取像元或计算变化。"
PAIR_PARCEL_SELECTED = "，第 {band} 层定标一致"
PAIR_PARCEL_DEFAULT = "，第 {band} 层按默认值补齐后定标一致"
PAIR_INSPECT_TITLE = "两期影像预检"
PAIR_INSPECT_DESCRIPTION = "核对两期影像的网格与层数，指定波段时核对定标信息。可附一份地块图层，同时核对编号、几何和坐标系，不读取像元或计算变化。"
PAIR_COUNT_STEPS = ["核对两期网格", "查看波段层数"]
PAIR_COUNTS = "前期有 {before} 层，后期有 {after} 层。"
RETAINED_VERSION = "本次未生成新结果，仍保留第 {version} 版。"
PAIR_LOCATION_CHECK = "请核对两期影像的定位信息，修正后按前期、后期的顺序重新添加影像。"
PAIR_GRID_SUMMARY = "两期影像网格一致。尚未核对具体波段的定标参数，也未读取像元。"
PAIR_INSPECT_STEPS = ["核对两期网格", "检查指定波段"]
PAIR_INSPECT_SUMMARY = "两期网格和第 {band} 层的定标参数一致。EPSG:{crs}，{width} 列 × {height} 行，分辨率 {dx} × {dy} 米。只核对了文件头，未读取像元或计算变化。"
PAIR_INSPECT_DEFAULT = "两期网格一致，第 {band} 层有缺失的定标参数，按默认值补齐后相符。EPSG:{crs}，{width} 列 × {height} 行，分辨率 {dx} × {dy} 米。只核对了文件头，未读取像元或计算变化。"
PAIR_INSPECT_ORDER = "按添加顺序，前期为 {before}，后期为 {after}。"
PAIR_COMMON = "两期使用相同比例 {scale} 和偏移 {offset}。先用后期减前期，再乘比例，公共偏移已抵消。"
PAIR_INSPECT_SCALE = "比例 {scale}，偏移 {offset}。"
PAIR_DESCRIPTION = "两期所选波段的描述不一致，请核实是否代表同一种观测。"
PAIR_CODE = "坐标系为 EPSG:{a} 和 EPSG:{b}"
PAIR_SHAPE = "列数×行数为 {w1}×{h1} 和 {w2}×{h2}"
PAIR_CELL = "分辨率为 {dx1}×{dy1} 米和 {dx2}×{dy2} 米"
PAIR_ORIGIN = "左上角东、北坐标为（{e1}，{n1}）和（{e2}，{n2}）米"
PAIR_SCALE = "比例为 {a} 和 {b}"
PAIR_OFFSET = "偏移为 {a} 和 {b}"
PAIR_UNIT = "原始单位标注不同"
CALIBRATION_RETRY = "请核对标定后重新提交两期影像。"
CALIBRATION_NUMBER = "第 {band} 层的比例或偏移写法有歧义，请核对影像中的数字。"
CALIBRATION_ZERO = {
    "offset": "第 {band} 层的偏移太小，读取后会变成零，请核对影像的标定信息。",
    "scale": "第 {band} 层的比例太小，读取后会变成零，请核对影像的标定信息。",
}
PAIR_ROUNDED = {
    "scale": "比例在文件中不同，舍入后才相同",
    "offset": "偏移在文件中不同，舍入后才相同",
}
PAIR_GRID_DETAIL = "前期和后期的{differences}。"
PAIR_BAND_DETAIL = "前期和后期第 {band} 层的{differences}。"
CHANGE_SAME = "两份文件内容相同，请核对前后期影像。"
PAIR_ASK_BOTH = (
    "要比较两张影像的第几层，数值相差多少算变化？请用数字填写“第几波段”和“阈值”，可以分开回答。"
)
PAIR_ASK_THRESHOLD = (
    "比较第 {band} 波段时，绝对差阈值取多少？请回复“阈值”加数值，单位与定标后的影像一致。"
)
PAIR_ASK_BAND = "绝对差阈值为 {threshold}，要比较哪个波段？请回复“第几波段”，用数字填写层号。"
PAIR_BAND_REPLY = "波段序号须为正整数，请重新填写要比较的波段。"
PAIR_NUMBERS = "请把波段序号和绝对差阈值分别写清楚，用逗号隔开。波段序号须为正整数。"
PAIR_PRECISION = (
    "当前精度无法完整保留这个阈值，取整或舍入可能改变统计结果。请核对所需精度后重新指定阈值。"
)
PAIR_LIMIT = "请填写一个完整的绝对差阈值，范围为 0.000001 到 10000000000，单位沿用影像定标后的数值单位。"
CHANGE_UNITS = "文件未标注波段单位，阈值按两期共同标定后的数值解释。"


def calibration_defaults(period: str, scale: bool, offset: bool) -> str:
    values = []
    if scale:
        values.append("比例按 1")
    if offset:
        values.append("偏移按 0")
    return f"{period}标定信息不全，缺失的{'、'.join(values)}处理。"


CHANGE_AREA_LABEL = "变化面积"
CHANGE_RATE_LABEL = "有效区变化率"
CHANGE_COVER_LABEL = "有效覆盖率"
NDVI_STOPPED = "没有计算植被指数，也没有改动已有结果。"
NDVI_UNSUPPORTED = "没有执行这条请求。一次只能计算一景影像的植被指数，不能同时处理其他任务。"
NDVI_UNCLEAR = "未能确定波段。请按影像中的实际顺序，分别为红光和近红外指定一个从 1 开始的整数层号。"
BAND_INTEGER = "波段层号应为从 1 开始的正整数，请按影像里的实际顺序填写。"
PAIR_VALIDITY_SUMMARY = (
    "全图 {total} 个像元里，两期都有效 {valid} 个，仅前期无效 {beforeInvalid} 个，"
    "仅后期无效 {afterInvalid} 个，两期都无效 {bothInvalid} 个。"
    "按两期都有效的像元计算，变化面积为 {area_text} 平方米。"
)
CHANGE_SUMMARY = (
    "全图变化面积为 {area_text} 平方米。"
    "增加 {increase} 个像元，减少 {decrease} 个，未变 {stable} 个，排除 {invalid} 个无效像元。"
)
ZONAL_CHANGE = "地块内变化面积为 {area_text} 平方米，增加 {increase} 个像元，减少 {decrease} 个。"
ZONAL_NO_VALID = "地块内没有两期都有效的像元，无法计算地块内变化面积。"


def zonal_all(area_text: str, unobserved: int, statuses: set[str]) -> str:
    start = f"全图变化面积为 {area_text} 平方米，"
    if unobserved and len(statuses) == 1:
        cause = ZONAL_CAUSES[next(iter(statuses))]
        if "no_valid" in statuses:
            return start + f"{unobserved} 个地块缺少有效观测，请核对空值和掩膜。"
        return start + ZONAL_CAUSE_COUNT.format(count=unobserved, detail=cause)
    if unobserved:
        return start + f"{unobserved} 个地块缺少有效观测，具体原因见计算过程。"
    return start + "所有地块都有有效观测。"


RASTER_STEPS = ["读取影像与空间参考", "核对波段并统计有效像元", "汇总影像预检结果"]
RASTER_SIZE = "这份 TIFF 有 {count} 层，宽 {width}、高 {height} 像元。"
RASTER_PERIOD = ("前期影像", "后期影像")
RASTER_PERIOD_PIXELS = "{period}的{detail}"
RASTER_PERIOD_ERROR = "{period}的定位信息有问题。{detail}"
RASTER_POSITION_MISSING = "缺少影像定位标签，请从原始数据导出带投影和像元大小的 GeoTIFF。"
RASTER_SCALE_CLASS = "第 {band} 层从左上角数第 {row} 行、第 {column} 列，按原始比例核对时，舍入会改变是否达到阈值的判断。未生成新的变化结果，请核对标定和单位。"
RASTER_DIFFERENCE = "两期影像第 {band} 层的整数差值会失去精度。请核对从左上角数第 {row} 行、第 {column} 列的原始值和单位。"
RASTER_INTEGER = "第 {band} 层有整数转为计算用的小数时会失去精度。请核对原始像元值和单位后再计算。"
RASTER_NODATA = "“{name}”的无数据值标记重复或无法按像元类型读取。请在原始影像中核对无数据值后重新导出。"
RASTER_GRID_FIELDS = {274: "方向", 33550: "像元大小", 33922: "定位点", 34735: "坐标系"}
RASTER_DUPLICATE = "影像的{field}标签重复，请核对原始资料并重新导出一份定位信息明确的影像。"
RASTER_ORIENTATION = (
    "影像采用了变换矩阵或方向标记不符，请提供北向上、无旋转并以像元大小和定位点标注的影像。"
)
RASTER_KEYS = "影像的坐标系标签不完整或有冲突，请核对原件的投影编号。"
RASTER_PROJECTION = "请提供以米为单位的投影影像，当前无法按 EPSG:{code} 计算。"
RASTER_PARAMETERS = {
    3077: "米制单位长度",
    3080: "中央经线",
    3081: "投影原点纬度",
    3082: "东偏移",
    3083: "北偏移",
    3092: "投影原点比例因子",
}
RASTER_PARAMETER_CONFLICT = "影像单独标注的{field}与 EPSG:{code} 的登记值不符，请核对原件的投影信息。"
RASTER_ANGLE = "无法用影像声明的角度单位核对 EPSG:{code} 的投影原点，请核对后以度为单位重新导出。"
RASTER_BASE = (
    "投影 EPSG:{code} 采用 EPSG:{base} 作为地理坐标系，"
    "影像中另有地理坐标系标记 {declared}，请核对两处的基准。"
)
RASTER_MODEL = "影像应使用投影坐标，以米为单位并按像元覆盖范围定位，请核对导出设置。"
RASTER_TIE = "像元大小或定位点记录有误，请核对原始定位参数。"
RASTER_SCALE = "像元大小超出当前支持范围，请核对分辨率和长度单位。"
RASTER_EAST = "无法确定影像的东西范围，请核对定位点和像元宽度。"
RASTER_NORTH = "无法确定影像的南北范围，请核对定位点和像元高度。"
RASTER_PREFIX = "EPSG:{code} 要求东坐标包含带号 {prefix}，请核对影像范围和投影编号。"
RASTER_NO_PREFIX = "EPSG:{code} 要求东坐标不带带号，请核对影像范围和投影编号。"
RASTER_REGISTRY = "无法核实 EPSG:{code} 的中央经线或东偏移量，请核对投影定义。"
RASTER_AREA = "影像范围无法与 EPSG:{code} 的适用范围对应，请核对投影编号、定位点和分辨率。"
RASTER_GRID = "EPSG:{crs}，像元大小 {dx:g} × {dy:g} 米。"
RASTER_BOUNDS = "投影范围（西、南、东、北）为 {bounds} 米。"
RASTER_MISSING = "各层合计排除 {n} 个无效样本，已计入掩膜、空值及非有限值。"
EMPTY_AND_CALIBRATION = "第 {layers} 层无有效像元，红光和近红外的定标信息也需要核对。"
RASTER_EMPTY = "第 {layers} 层无有效像元。"
BAND_STEPS = ["读取影像", "核对波段标签", "整理波段信息"]
BAND_REVIEW = "{reason}请复核产品说明及波段标签后重新拖入影像。"
ASK_NIR = "已记下红光在第 {red_band} 层。近红外在第几层？"
ASK_RED = "已记下近红外在第 {nir_band} 层。红光在第几层？"
BAND_ASK = "{reason}红光和近红外分别在第几层？请按产品说明回答。"
BAND_CODES = "B04 在第 {red_band} 层，B08 在第 {nir_band} 层。依据为{origin}。"
BAND_RESULT = "红光在第 {red_band} 层，近红外在第 {nir_band} 层。依据为{origin}。"
BAND_ORIGINS = {
    "labels": "文件内的波段标签",
    "user": "你提供的层号",
    "wavelength": "文件内 Sentinel-2A 的中心波长和标签",
}
OVERVIEW_ONLY = "文件含缩略图。本次只使用原始分辨率的影像。"
BAND_STATS = "统计使用原始像元值，排除无效值和文件声明的空值，未进行定标。"
PAIR_CHECKED = (
    "读到 {controls} 个控制点和 {checks} 个检查点，已核对编号、角色、坐标与点位分布，未拟合参数。{scope}"
)
PAIR_UNKNOWN = "两组投影和高程基准尚未核对。"
PAIR_COLUMNS = (
    "同名点表内未标注投影和高程基准，本次按声明计算。"
    "按东、北、高的顺序读取源点 {source[east]}、{source[north]}、{source[height]}，"
    "参考点 {reference[east]}、{reference[north]}、{reference[height]}。"
)
PAIR_SOURCE_ONLY = "仅核对了源点投影，参考点投影与高程基准仍需确认。"
PAIR_EXTENT = "{role}范围（东 E，北 N）({}, {}) 至 ({}, {})，高程 H {} 至 {}。"
PAIR_CODING = "同名点 CSV，编码 {encoding}。"
PAIR_SOURCE = "源点"
PAIR_REFERENCE = "参考点"
SURVEY_ZONE = "{role}东坐标与 EPSG:{code} 不符，应含第 {zone} 带带号。请核对坐标列和投影声明。"
SURVEY_POINT_KIND = {"control": "控制点", "check": "检查点"}
SURVEY_EXTENT_LOCATION = "第 {line} 行{point}「{name}」，请核对 {columns}。"
SURVEY_EXTENT_COUNT = "{role}有 {count} 个点需核对。"
SURVEY_SOURCE_ROLE = "源坐标"
SURVEY_REFERENCE_ROLE = "参考坐标"
SURVEY_BAD_UNIT = "{role}疑似经纬度，这里需要米制投影坐标。"
SURVEY_SWAPPED = "{role}东西和南北方向疑似颠倒，请按原始资料核对。"
SURVEY_OUT_OF_BOUNDS = "{role}不在投影适用范围内，请复核坐标系和投影带。"
SURVEY_HEIGHT = "{name} 的源点与参考点采用哪个共同高程基准？"
SURVEY_DATUMS = {v: v for v in ("1985 国家高程基准", "椭球高", "同一项目独立高程")}
SURVEY_UNVERIFIED = {
    "epsg": "请先核实测量记录，填写 {name} 源点与参考点共同使用的米制投影 EPSG 编号。",
    "datum": "请先核实测量记录，填写 {name} 源点与参考点共同使用的高程基准。",
}
SURVEY_EPSG = "请提供 {name} 源点与参考点共同使用的米制投影 EPSG 编号。"
SURVEY_LOAD = "{name}，编码 {encoding}。源点和参考点采用 EPSG:{epsg}，高程为{datum}。"
SURVEY_STEPS = ["读取点对", "核对坐标与点位分布", "拟合并独立检查", "保存检核结果"]
HELMERT_TITLES = {
    "translation_scale": "三维四参数",
    "position_vector": "七参数 · 位置矢量法",
    "coordinate_frame": "七参数 · 坐标框架法",
}
SPATIAL_REFERENCES = "请分别标明源点和参考点的投影，例如“源 EPSG:4547，参考 EPSG:32650”。"
SPATIAL_DATUM = "两侧高程是否都是椭球高？请按原始资料回答。"
SPATIAL_MODEL = {
    7: "请说明用位置矢量法还是坐标框架法，两种方法的旋转符号相反。",
    4: "请核对模型。若使用三平移和一个尺度差，请回复“三平移一尺度”。",
}
SPATIAL_SUMMARY = (
    "{controls} 个控制点参与拟合，{checks} 个检查点的三维均方根误差为 {checkSpatial:.6g} 米。{method}。"
)


def spatial_scope(planar: int, space: int | None) -> str:
    if space is None:
        return f"平面外推 {planar} 个，控制点围不成三维体，无法判断三维外推。"
    return f"平面外推 {planar} 个，三维外推 {space} 个，分别按源点的平面和地心凸包统计。"


HELMERT_LOAD = "{name}，编码 {encoding}。源点与参考点均按投影东、北坐标和椭球高读取。"
HELMERT_METHODS = {
    "translation_scale": "三维四参数，三平移和一个尺度差，固定零旋转",
    "position_vector": "布尔沙七参数，位置矢量法，小角度线性化",
    "coordinate_frame": "布尔沙七参数，坐标框架法，小角度线性化",
}
HELMERT_NOTE = "{method}。仅用控制点在地心直角坐标中拟合，残差取参考投影中的预测值减实测值。参考地心坐标按投影往返差做一次数值修正。三维范围依据源控制点的地心坐标。"
HELMERT_CRS = "源点 EPSG:{source} 转入地心 EPSG:{a}，参考点 EPSG:{target} 转入地心 EPSG:{b}。两侧均使用各自的椭球高，单位为米。"
SURVEY_EXAMPLE = "点号、角色和坐标均与归档示例一致，结果仅供演示。"
SURVEY_METHOD = "只用控制点拟合。残差为预测值减参考值，旋转从东向北为正，高程仅做常数平移。"
BUFFER_RECHECK_CRS = "坐标复核未通过，未打包。"
BUFFER_ZIP_TITLE = "地块覆盖包"
BUFFER_ZIP_DESCRIPTION = "重新核对指定版本，将覆盖面、已要求的未覆盖面和逐地块统计打包。"
BUFFER_ZIP_STEPS = ["核对原始图层", "复算地块覆盖面积", "核对打包文件"]
ZIP_BOTH = "覆盖面、未覆盖面"
ZIP_COVERAGE = "覆盖面"
CSV_ID_ESCAPE = "统计表中部分编号前加了一个单引号。按文本读取编号，再去掉开头的一个单引号即可还原。"
MU_LABEL = "亩"
ZIP_AREA_ZERO = "整块面积显示为零，实际大于零"
ZIP_COVERED_ZERO = "覆盖面积显示为零，实际大于零"
ZIP_REMAINING_ZERO = "未覆盖面积显示为零，实际大于零"
ZIP_PERCENT_ZERO = "覆盖率显示为 0%，实际有部分覆盖"
ZIP_PERCENT_FULL = "覆盖率显示为 100%，实际仍有部分未覆盖"
ZIP_EXAMPLE = "地块“{id}”的{reason}"
ZIP_ROUNDED = "统计表的舍入影响了 {count} 个地块，例如{example}，请核对地块明细。"
BUFFER_ZIP_ROUNDED = "第 {version} 版的覆盖包内有{layers}和 {parcels} 个地块的统计表，面积按平方米保留四位小数，覆盖率保留三位小数，仅供探索核对。"
BUFFER_ZIP_REVISED = "已备好 {radius} 米缓冲区的覆盖包，覆盖{side} {count} 个地块，去重后约 {value} {unit}，表内面积用平方米，仅供探索核对。"
BUFFER_ZIP_CHANGED = "{radius} 米缓冲区覆盖{side} {count} 个地块，去重后约 {value} {unit}。已备好覆盖包，表内面积用平方米，仅供探索核对。"
OLD_RADIUS = "旧版的计算距离与原话不一致。"
RECHECK_RADIUS = OLD_RADIUS + "请核对后重新说明距离和单位，再修改这张图。"
BUFFER_ZIP_REVIEW = (
    OLD_RADIUS
    + "第 {version} 版沿用原计算距离，压缩包含{layers}和 {parcels} 个地块的统计表，仅供探索核对。"
    "面积以平方米计，保留四位小数，覆盖率保留三位小数。"
)
BUFFER_ZIP_READY = "已核对第 {version} 版的 {parcels} 个地块。压缩包内有{layers}和逐地块统计表，面积以平方米计，保留四位小数，覆盖率保留三位小数。仅供探索核对。"
NDVI_ZIP_TITLE = "植被指数统计包"
NDVI_ZIP_DESCRIPTION = "复核历史版本的单景 NDVI 原网格和统计，导出 GeoTIFF 和 CSV。"
NDVI_ZIP_STEPS = ["核对原始影像", "复算植被指数", "核对网格和统计表"]
NDVI_ZIP_READY = (
    "已核对第 {version} 版的 {pixels} 个有效像元。压缩包内有植被指数影像和整幅统计表，仅供探索核对。"
)
BUNDLE_TITLE = "平面四参数检查包"
BUNDLE_DESCRIPTION = "按项目版本复算并核对，导出平面四参数、独立检查点残差和分布。"
BUNDLE_READY = "已核对第 {version} 版的平面四参数和 {checks} 个独立检查点。压缩包内有转换参数、残差表和分布表，仅供探索核对。"
BUNDLE_STEPS = ["核对版本来源", "复算平面四参数", "核对检查点文件"]

SURVEY_SPACE_VERIFIED = (
    "已按所选模型逐点复核地心转换参数、三维位置和距离，以及投影后的东、北、高程残差方向。"
)
SURVEY_PLANE_VERIFIED = "已按控制点复核四参数和高程平移量，并核对每个点的东、北和高程残差及方向。"
SURVEY_REVIEWED = (
    "已逐点核对平面位置，控制点凸包内部 {inside} 个检查点，边界 {boundary} 个，外推 {outside} 个。"
)


def survey_distribution(inside: int, boundary: int, outside: list[str], distance: float) -> str:
    total = inside + boundary + len(outside)
    summary = (
        f"按源点的平面坐标核对，控制点凸包内部 {inside} 个、边界 {boundary} 个、外部 {len(outside)} 个。"
    )
    if outside:
        examples = "、".join(outside[:5])
        label = "前 5 个外部点" if len(outside) > 5 else "外部点"
        summary += f"{label}为 {examples}，最大外推距离 {distance:.6g} 米。"
    return summary + f"全部 {total} 个独立检查点均计入误差统计。"


def survey_outside(count: int, distance: float) -> str:
    shown = f"{distance:.3f}"
    if distance and float(shown) == 0:
        shown = f"{distance:.8g}"
    return f"{count} 个检查点位于平面控制点凸包之外，最大外推距离 {shown} 米。"


SURVEY_SUMMARY = "用 {controls} 个控制点拟合，另用 {checks} 个检查点核对。检查点平面均方根误差为 {checkRmse:.6g} 米，高程均方根误差为 {checkHeight:.6g} 米。"
CSV_PUBLIC_FIELDS = frozenset(
    ("测站编码", "横距", "纵距", "epsg", "crs", "坐标系", "目标坐标系", "epsg编号", "源坐标系")
)
CSV_POSITION = "第 {column} 列"
CSV_FIELD_POSITION = "{field}（第 {columns} 列）"
CSV_ID = "点号列 {field} 为空、超过 {limit} 个字符或含不可打印字符。"
CSV_DECIMAL = "坐标列 {field} 需要填写有效的十进制数字。"
SITE_RANGE = "坐标列 {field} 的绝对值不能超过 {limit}，请核对数值和单位。"
CSV_FINITE = "坐标列 {field} 超出有限数值范围，请检查指数。"
CSV_UNKNOWN = "未识别 {field} 中的坐标系。"
CSV_CONFLICT = "{field} 中的坐标系与本表采用的 EPSG:{epsg} 冲突。"
CSV_WIDTH = "读到 {actual} 列，表头有 {expected} 列，请检查分隔符。"
PAIR_RANGE = "{field} 超出点对表的读入范围，坐标和高程的绝对值须小于 {limit}。请核对单位和原表。"
SAVED_PAIR_ROLES = "按旧版记录复核时忽略了角色前后的空格。重新计算前请核对原表的角色列。"
PAIR_ROLE = "角色列 {field} 请填写 control（控制点）或 check（检查点），前后不要留空格。"
PAIR_FIELDS = "、"
CSV_DUPLICATE = "{fields} 与第 {first} 行重复。"
ZIP_IMPORT = "已从 {name} 在内存中读取 {count} 份文件。"
ATTACHMENT_TYPES = {
    "tiff": "TIFF",
    "geojson": "GeoJSON",
    "gpkg": "GeoPackage",
    "csv": "CSV 点表",
    "shp": "SHP",
    "survey": "CSV 同名点",
    "unknown": "未知文件",
}
GEOMETRY_NAMES = {
    "Point": "点",
    "MultiPoint": "多点",
    "LineString": "线",
    "MultiLineString": "多线",
    "Polygon": "面",
    "MultiPolygon": "多面",
}
ATTACHMENT_RASTER = "{width} × {height}，{count} 个波段，仅检查网格"
ATTACHMENT_PAIRS = "{controls} 个控制点，{checks} 个检查点，拟合时需说明投影和高程基准"
ATTACHMENT_VECTOR = "{count} 个{kinds}要素"
FIELD_MISSING = "共有 {columns} 个不同字段，{missingRows} 个要素缺字段，首处为第 {firstMissing} 个要素。"
FIELD_EMPTY = "{emptyRows} 个要素有空值，首处为第 {firstEmpty} 个要素。"
ATTACHMENT_BOUNDS = "范围 ({}, {}) 至 ({}, {})"
ATTACHMENT_ASSUMED = "未声明坐标系，暂按经纬度读取"
PARAMETER_LABELS: dict[str, str] = {
    "title": "成果标题",
    "measurement": (
        "只在周边查询或缓冲区中核对一项。distance 为最近距离（米），area 为整块面积，"
        "covered 和 remaining 为缓冲区覆盖和未覆盖面积（平方米）。"
        "coverage_percent 为缓冲区覆盖率（百分数）。不能和 change_only=true 同用。"
    ),
    "identifier_source": "从该版原文件核对编号字段或临时编号，不能和单项测量或 change_only=true 同用。",
    "zone_metric": "只查一个地块的一项分区读数。assigned_count 为按中心位置分给该地块的全部像元数，包含无效像元。change_count、valid_count 分别为变化和有效像元数。invalid_count 为至少一期无效的像元数。before_only_invalid_count、after_only_invalid_count、both_invalid_count 分别为仅前期、仅后期和两期都无效的像元数。increase_count、decrease_count、stable_count 分别为增加、减少和未变像元数。change_percent 为变化像元占有效像元的百分比，valid_percent 为有效像元占分给该地块像元的百分比。不能与面积、距离、编号来源或 change_only=true 同用。",
    "change_only": "只查两期影像的地块变化面积，不能用整块面积或缓冲区覆盖面积代替",
    "parcel_id": "图中的地块编号，保留大小写、内部空格和前导零",
    "residual": "按公共点号读取一项残差，单位为米。deltaE、deltaN、deltaH 分别是东、北、高差残差，horizontal 是平面残差，spatial 是地心残差长度。",
    "axis": "按点号读取同一版的一项坐标。east 为东坐标，north 为北坐标，longitude 为经度，latitude 为纬度。公共点取源点位置。",
    "point_id": "原始点号，区分大小写、全角字符和前导零",
    "peak": "只比较检查点的逐点记录。horizontal 为平面残差，height 为高程残差绝对值，spatial 为地心残差长度。不能与点号同用。并列时返回总数和表中前 3 个点号。",
    "version": "项目中的成果版本号，从 1 起",
    "branches": "是否列出全部分支",
    "datum": "控制点和检查点统一使用的高程基准",
    "variant": "三维转换方法及旋转约定",
    "source": "输入坐标系的 EPSG 编号",
    "target": "目标坐标系的 EPSG 编号",
    "epsg": "计算投影的 EPSG 编号",
    "target_epsg": "参考点投影的 EPSG 编号",
    "radius": "缓冲或查询半径，以米计",
    "unit": "半径单位，米",
    "width": "高斯投影的分带宽度，以度计",
    "meridian": "中央经线，经度以度计",
    "prefix": "东坐标是否含带号",
    "central": "自定义投影的中央经线，经度以度计",
    "gaussian_height": "抵偿面椭球高，以米计，须指定高斯平均曲率半径对应的纬度",
    "gaussian_latitude": "计算高斯平均曲率半径的代表纬度，以度计",
    "scale_factor": "中央经线比例因子，无量纲",
    "false_east": "东加常数，以米计",
    "false_north": "北加常数，以米计",
    "reviewed_bands": "是否已按产品说明核对本次手填的红光和近红外层号",
    "summary_only": "是否仅查看压缩包中的文件，不指定影像时相",
    "named_pair": "是否按 B04 和 B08 名称查找波段",
    "band": "用于比较的影像层号，从 1 起",
    "grid_only": "只核对网格和波段数，不能同时指定层号",
    "red_band": "红光层号，从 1 起",
    "nir_band": "近红外层号，从 1 起",
    "threshold": "定标后差值的绝对变化阈值，沿用影像数值单位",
    "side": "按方向筛选地块，all 表示不限方向",
    "shared_crs": "是否明确声明两层的源坐标系与计算投影相同",
    "site_label": "作为缓冲对象的地物名称",
    "sites_format": "缓冲对象的文件格式",
    "area_unit": "显示面积的单位，地块文件仍用平方米",
    "export_uncovered": "是否另存未覆盖面图层",
    "export_coverage": "是否另存覆盖面图层",
}

PARAMETER_ROLES = {
    ("gis.near", "site_label"): "按最近距离查询的参照地物名称，核对的是参照图层，不是地块图层。",
    ("project.parcels", "area_unit"): "本次查询的面积单位，只能与 area、covered 或 remaining 同用。",
    ("project.parcels", "site_label"): "限定最近距离的参照地物，只能与 distance 同用。",
    ("data.check", "epsg"): "矢量预检的计算投影 EPSG 编号，须同时声明源坐标系",
    ("data.parcel_check", "epsg"): "地块预检的计算投影 EPSG 编号，须同时声明源坐标系",
    ("survey.helmert", "epsg"): "源点投影的 EPSG 编号",
    ("survey.fit", "epsg"): "源点和参考点共用的投影 EPSG 编号",
    ("rs.check_pair", "source"): "附地块时使用的地块源 EPSG 编号，可由同名投影文件或图层登记提供",
    ("rs.zonal", "source"): "地块源 EPSG 编号，可由同名投影文件或图层登记提供",
    ("data.gpkg_catalog", "source"): "用于核对图层登记的 EPSG 编号",
}

DEFAULT_REASONS: dict[str, str] = {
    "band": "缺少层号时须明确选择仅核对网格，不会自动选层。",
    "grid_only": "通常检查指定波段，选层前可明确要求只查网格。",
    "gaussian_height": "未指定时不做抵偿面改正。",
    "gaussian_latitude": "不推断代表纬度。",
    "scale_factor": "未指定比例因子或抵偿方法时采用 EPSG:4547 的中央经线比例因子。",
    "title": "命令预设的显示标题，不参与计算。",
    "identifier_source": "默认不附带编号来源。",
    "measurement": "按保存的成果读取明细，不单选一项。",
    "zone_metric": "默认不单列地块像元比例或计数。",
    "change_only": "按成果类型读取地块、缓冲区或变化面积明细。",
    "point_id": "未指定点号和残差类型时只统计测点数量。",
    "residual": "默认不单列某个公共点的残差。",
    "axis": "默认返回点号对应的位置，不单列某项坐标。",
    "peak": "默认不比较检查点的残差。",
    "version": "指向当前版本，不自动选取被撤销的版本。",
    "branches": "默认追溯指定成果的来源。",
    "epsg": "未声明时先核对输入和坐标要求。",
    "datum": "未声明时核对资料或追问，不代选高程基准。",
    "reviewed_bands": "默认按影像标注核对，未声明复核时拒绝相反的层号。",
    "summary_only": "默认不接受压缩包中顺序不明的两幅影像。",
    "named_pair": "默认根据影像中的波段信息识别，不指定产品编号。",
    "red_band": "核对影像证据，无法唯一识别时追问。",
    "nir_band": "核对影像证据，无法唯一识别时追问。",
    "source": "未指定编号，按输入资料和本命令的坐标要求核对。",
    "width": "沿用 CGCS2000 的 3 度分带模式，6 度带需明确指定。",
    "target": "该命令仅返回 CGCS2000 经纬度。",
    "shared_crs": "默认未给出共用投影声明。",
    "export_uncovered": "未要求额外输出未覆盖面。",
    "export_coverage": "未要求额外输出覆盖面。",
    "sites_format": "未限定格式，读取实际输入。",
    "site_label": "未指定地物名称。",
    "area_unit": "未请求显示单位换算，计算保留平方米。",
}

ERRORS = {
    "raster_review": "影像计算或导出回读的结果未通过核对，已停止保存。原件和上个版本都保留。",
    "ndvi_example_bands": "影像与归档示例一致，请按示例说明指定红光第 3 层、近红外第 4 层。",
    "pixel_table": "有效性分区的像元分项与原图网格不一致，已停止生成结果。",
    "custom_precision": "加常数过大或反算丢失精度，本次没有输出坐标。请核对东、北加常数和单位。",
    "custom_params": "请写全中央经线和东、北加常数，例如“2000 自定义三度带，中央经线 114.25 度，东加常数 500000 米，北加常数 0 米”。",
    "custom_height": "抵偿面计算需要项目明确的椭球高与方法。采用高斯平均曲率半径时请同时写明代表纬度，不能另给比例因子。",
    "custom_extent": "有点超出了指定中央经线的三度带或 CGCS2000 登记范围。请核对点位和中央经线。",
    "radius_dimension": "缓冲区需要半径。请核对直径、周长或宽度的含义，再用半径和单位重新说明范围。",
    "radius_unclear": "半径还没有确定。请核实后告诉我缓冲对象、半径和单位。",
    "radius_conflict": "我没法确定用哪个半径。请把数值和单位写在一起，给出一个完整的半径或两个明确的备选距离。",
    "radius_target": "这个距离用在哪里？如果要改缓冲范围，请在距离前写“半径改为”。",
    "area_length": "这里给的是长度。要调整半径，请说“半径改为 100 米”。要换面积单位，可以说“面积改用亩”。",
    "area_context": "请先说明要统计哪一处缓冲区的覆盖面积和半径。",
    "format_unknown": "未识别文件类型，请核对扩展名和格式。",
    "encoding_choice": "有多种可用编码，发送后请按样例选择。",
    "zip_scope": "请只添加要查看的 ZIP 压缩包。要一起查看散文件，请说“数据摘要”。",
    "zip_member": "压缩包含有不支持的文件、空文件、加密项或无法核对的路径。请只打包数据文件，中文文件名用 UTF-8。",
    "zip_invalid": "压缩包无法完整读取，请检查 ZIP 文件是否完好，GeoJSON 请使用 UTF-8。",
    "zip_limit": "每批最多 10 份文件，单个 ZIP 和本批解压内容各限 64 MiB。请分批添加。",
    "zip_group": "同名 SHP 组件分散在不同位置，请放在同一目录并一起打包。",
    "zip_order": "无法从压缩包确定影像的前后期。请按前期、后期顺序分别添加两幅 TIFF。",
    "web_extent": "点坐标超出 Web 墨卡托的计算投影适用区域，请核对坐标单位与范围。",
    "utm_datum": "请使用明确标注 WGS 84 经纬度或 WGS 84 UTM 分带的点表，暂不做基准转换。",
    "utm_band": "请核对 UTM 带号、南北半球和全部点位的适用范围。",
    "web_datum": "请使用明确标注 WGS 84 经纬度或 Web 墨卡托的点表，暂不做基准转换。",
    "spatial_height": "三维拟合需要两侧各自的椭球高，缺少高程转换模型时不能使用正常高。",
    "survey_header": "请添加八列点对 CSV，表头使用 id、role、E、N、H、ref_E、ref_N、ref_H，角色为 control 或 check。",
    "survey_rows": "点对数据有误，未进行拟合。",
    "survey_count": "控制点和独立检查点各需至少 3 个。",
    "batch_memory": "当前可用内存不足或无法核对，未开始解码这批文件。请检查可用内存后重试。",
    "survey_memory": "当前可用内存不足或无法核对，未继续读取这份点表。请检查本机可用内存后重试。",
    "split_number": "数字中间有空格，请核对后连续填写。不同的值可以用逗号隔开。",
    "split_code": "坐标系编号的数字之间有空格，请核对原始资料后连续填写 EPSG 编号。",
    "survey_references": "源点与参考点需要使用同一投影和高程基准，请核对原始测量记录。",
    "survey_extent": "源点或参考点超出投影适用范围，请核对编号、带号和东、北坐标。",
    "buffer_only": "这版没有地块覆盖面积，请指定做过缓冲区叠加的版本。",
    "ndvi_only": "这版没有植被指数结果，请指定计算过植被指数的版本。",
    "history_files": "这次没有导入附件，也没有切换版本。请单独发送撤销或重做要求。",
    "rename_files": "改标题只作用于已有成果。这次没有导入附件，请单独发送改名要求。",
    "plane_only": "这版没有平面四参数结果。请指定做过平面四参数拟合的版本。",
    "survey_review": "逐点核对时发现转换参数、点位、外推距离或残差统计不符，这次未保存结果。",
    "survey_degenerate": "点位重复、近似共线或尺度退化，无法可靠拟合和检核。",
    "survey_height": "请按原始资料确认源点与参考点使用的共同高程基准。",
    "zonal_window": "影像分块超出范围或重复，未保存分区统计。",
    "zonal_flags": "变化分类与两期有效像元标记不符，未保存分区统计。",
    "zonal_incomplete": "有影像分块遗漏，未保存分区统计。",
    "zonal_balance": "地块内外像元数、变化分类或共边归属没有对上，未保存分区统计。",
    "zonal_area": "地块投影面积与影像内覆盖面积无法核对，未保存分区统计。",
    "zonal_id": "按地块统计变化需要明确的地块编号，无法使用临时顺序编号。",
    "zonal_source": ZONAL_SOURCE,
    "zonal_projection": "按地块统计变化面积需要米制投影的地块图层。请核对原始坐标系，若是经纬度，请先投影后再导入。",
    "zonal_metric": "你要按地块统计什么？要比较前后两期，可以说“按地块统计变化面积”。",
    "zonal_input": "请按前后期顺序添加两幅 TIFF 和一份地块面图层，支持 GeoJSON、GeoPackage 或同名的 SHP、DBF、PRJ 文件组。",
    "pair": "请按前期、后期顺序添加两份 TIFF 影像，并指定波段和绝对差阈值。",
    "pair_grid": "两期的坐标系、大小、像元分辨率或原点不一致，未重采样。请先核实网格。",
    "pair_calibration": "两期所选波段的比例、偏移或单位不一致，未做差值计算。",
    "pair_empty": "两期没有共同有效像元，请核对影像的掩膜和空值。",
    "pair_overflow": "两期影像差值超出计算范围，请核对像元值和定标。",
    "raster_empty": "有波段没有有效像元，请核对掩膜和空值设置。",
    "grid": "需要具有有效投影坐标、北向上且无旋转的单景 GeoTIFF，请核对投影编号和影像范围。",
    "raster_memory": "当前可用内存不足或无法核对。请释放内存后重试，或先用范围更小的影像。",
    "calibration": "波段缩放、偏移或单位无法用于一致的定标，请核对影像。",
    "ndvi_empty": "没有可用于计算植被指数的像元，请检查空值、掩膜及波段之和。",
    "ndvi_overflow": "计算超过数值范围，请复核像元和定标信息。",
    "raster": "请添加一份二维多波段 TIFF 影像，检查文件、内嵌标签及压缩格式。",
    "raster_block": "影像单块解压体积过大，请按较小的瓦片重新导出。",
    "band_repeat": "同一波段出现了多个层号，请分别说明红光和近红外的层号。",
    "band_same": "红光和近红外必须使用不同的波段层号。",
    "band_disagreement": "手动层号与文件内的波段标注不符，请核对产品说明。",
    "band_range": "所选层号超过了影像的波段数，请核对后重新填写。",
    "project_scope": "请在对应的项目对话中查看成果来源，无需添加文件。",
    "point_residual": "请按点号一次查一项残差，单位为米。例如，测点004的东残差是多少米？",
    "point_coordinate": "请一次查一项坐标。东坐标和北坐标用米，经度和纬度用度。例如，测点001的东坐标是多少米？",
    "point_metre": "这版记录的是以米为单位的东坐标和北坐标。要查经度或纬度，请指定经纬度版本。",
    "point_degree": "这版记录的是经度和纬度。要查东坐标或北坐标，请指定投影后的版本。",
    "point_metric": "请一次指定一种检查点残差，例如“哪个检查点的平面残差最大”。也可以比较高程残差绝对值或地心残差长度。",
    "point_survey": "请先用公共点完成拟合，再查看残差。",
    "point_spatial": "这版只做了平面拟合，没有地心残差。可以问“哪个检查点的平面残差最大”。",
    "point_format": "请一次定位一个完整点号。点号含空格或汉字时请加引号，例如，定位点号“北塘 1”。",
    "point_result": "请先完成点表坐标转换或公共点拟合，再按点号查看位置。",
    "point_inputs": "按点号查找会使用已生成的点图。请先说明要怎样处理新附件。",
    "point_duplicate": "这版图里有相同的点号，无法确定唯一位置。请核对原始点表。",
    "lookup_changed": "有一条定位记录与保存时不一致，已隐藏这条答复与标记。请核对编号后重新询问。",
    "parcel_missing": "这版图中找不到完全相同的地块编号。请核对大小写、空格和前导零。",
    "parcel_result": "请先查询周边地块、生成缓冲区或按地块统计两期影像变化，再按编号查看。",
    "parcel_site": "这版的距离记录无法确认是到所问地物的距离。请核对地物名称或指定另一版。",
    "parcel_measure": "这版只有影像变化统计。要查缓冲区的覆盖情况，请指明缓冲区版本。距离和整块面积也可从周边查询中查看。",
    "parcel_coverage": "周边查询只记录整块面积。要查覆盖面积、未覆盖面积或覆盖率，请指明缓冲区的版本。",
    "parcel_change": "请先按地块统计两期影像的变化面积，或指明已有分区结果的版本。",
    "parcel_or_radius": (
        "这是地块编号，还是要修改查询距离？请把编号放在引号里，例如定位地块“800米”。"
        "如果要改距离，可以说“半径改成800米”。"
    ),
    "parcel_inputs": "定位地块会使用已有地图，请先移除新附件。",
    "zone_invalid_question": "请一次只问一块地的一项读数。可以问无效像元总数，或指定仅前期无效、仅后期无效、两期都无效，例如“地块6有几个仅前期无效的像元”。",
    "zone_question": "请一次只问一块地的一项读数，例如“地块5有几个变化像元”。变化率按有效像元计算，有效像元占比按分给该块的全部像元计算。",
    "parcel_format": "请一次只定位一个地块，编号里有中文或空格时加上引号，例如定位地块“西区 01”。",
    "point_missing": "这版图中找不到完全相同的点号。请核对大小写、全角字符和前导零。",
    "version_missing": "当前对话中找不到这个版本，请核对版号。",
    "duplicate_file": "文件名重复，无法区分各份数据。请分别命名后重新拖入。",
    "site_column": "请为点号、东坐标和北坐标分别选择表里不同的列。坐标系列保留用于核对。",
    "csv_header": "点表需要点号、东西方向和南北方向三列，列名要清楚且不重复。可使用点号、经度、纬度或 id、E、N。",
    "csv_rows": "点表有错误，未导入任何行。请按下面的行号检查。",
    "csv_units": "坐标列单位和 EPSG 坐标系不一致，请核对经纬度和米制坐标。",
    "csv_source": "没有识别出原始坐标系。请按原始资料输入有效的 EPSG 编号。",
    "csv_encoding": "点表无法无损读取，请核对编码是否为 UTF-8、GBK 或 GB18030。",
    "csv_axes": "请按原始资料选择 X、Y 对应的方向。",
    "degrees": "经纬度越界，请核对是否把米制坐标当成了度。",
    "metres": "源坐标疑似经纬度，但文件声明的单位为米，请核对原始坐标系。",
    "projected_axes": "东、北坐标可能颠倒，请核对两列的顺序。",
    "source_extent": "有点位不在源投影适用区域内，请核对文件声明的坐标系。",
    "six_band": "这个六度带的中央经线或带号不在登记范围内，请核对原始资料。",
    "target_code": "请指定一个可用的目标坐标系。可用 CGCS2000 经纬度 EPSG:4490、六度带 EPSG:4491 至 4512、三度带 EPSG:4513 至 4554 或 WGS 84 UTM 分带（如 UTM 50N）。网页点表可说“转成 Web 墨卡托”或“转回 WGS84 经纬度”。",
    "target_conflict": "目标 EPSG 编号与带号要求矛盾。请核对后重新指定目标坐标系。",
    "band": "中央经线或点位不符合计算投影适用区域，请核对中央经线或带号。",
    "prefix": "东坐标的带号与计算投影适用区域不符，请核对带号和坐标顺序。",
    "datum": "需要明确标注 CGCS2000 的数据，暂不做不同大地基准之间的转换。",
    "axes": "经纬度越界，轴序可能颠倒，请核对是否经度在前、纬度在后。",
    "points": "请添加一份二维点图层，每个要素一个点。",
    "point_id": "点号有重复，请先核对点号。",
    "encoding": "属性编码与文件不符或暂不支持，请核对 CPG，支持 UTF-8、GBK 和 GB18030。",
    "shp_index": "SHP 记录不连续，或与 SHX 索引不一致，无法逐条核对图形和属性。请从同一份数据重新导出整组文件。",
    "parts": "请一起添加同名的 SHP、DBF、PRJ，若有 SHX 和 CPG 也一起添加，并核对文件是否完整。",
    "redo": "没有可恢复的修改。",
    "integrity": "项目中的数据或参数来源与原记录不一致，请核对备份。",
    "fields": "各要素的字段不一致，合并后可能缺少属性。",
    "nulls": "有字段没填，按该字段汇总时可能漏算。",
    "balance": "覆盖面积和剩余面积没有对上，请核对边界或距离。",
    "preferences": "本机设置无法读取，本次没有改动。请打开设置，重新选择文件写入方式。",
    "gateway": "模型没有返回可核对的查询范围，本次没有改动。可切回本机查询。",
    "denied": "未启用外发或没有本机密钥，本次没有改动。可在设置里切回本机查询。",
    "params": "请写一个带单位的正数，例如 500 米。",
    "command": "暂时只会查水源附近的地块。可以说“用示例数据试试”。",
    "files": "请一起添加地块边界和水源位置两个图层，支持 GeoJSON、SHP 文件组和 CSV 点表。",
    "field_repeat": "GeoJSON 同一对象内有重复字段，请核对原文件后重新导入。",
    "properties": "要素属性格式有误，请使用字段对象或空值。",
    "feature_id": "请用整数或不超过 80 个可打印字符的文本作为要素编号。",
    "json": "文件读不出来。请检查是不是 UTF-8 编码的 GeoJSON 要素集合。",
    "geometry": "坐标或边界有问题。请检查是否为有效、闭合的二维几何，东坐标在前。",
    "overlap": "地块相互重叠，合计会重复。请核对边界后再试。",
    "parcel_input": "请提供一份地块面图层，可用 GeoJSON、GeoPackage 或同名 SHP 文件组。",
    "gpkg_identifier": "这列不能唯一标识地块，请换一个编号字段。",
    "gpkg_choice": "请从文件登记的图层或编号字段中选择。",
    "gpkg_input": "地块文件无法读取。请核对 GeoPackage 目录和文件是否完整。",
    "gpkg_layer": "部分图层不符合地块面要求，请在检查记录中核对。",
    "gpkg": "未能校验导出的面图层，请核对原始地块边界。",
    "sites_format": "这条指令要求 CSV 点表，请同时提供一份 CSV 点表和一份地块图层。",
    "metric_required": "缓冲分析需要以米为单位的计算投影，请核对目标 EPSG 编号。",
    "grid_roles": "坐标系声明不完整或存在多个候选。请分别写明源 EPSG 编号和计算投影 EPSG 编号。",
    "transform_missing": "本机无法建立指定的坐标转换，请核对源坐标系和计算投影。",
    "check_vector_only": CHECK_VECTOR_ONLY,
    "source_conflict": "输入图层的坐标系与指定的源 EPSG 不一致，请核对原始文件和编号。",
    "site_conflict": "查询对象与参照图层的文件名不符，请核实选择的图层。",
    "crs": "没法可靠地对齐这两份数据。请核对坐标系、投影带和坐标顺序。",
    "roles": "分不清哪份是地块。请用“地块”标明要统计的面，另一份按实际地物命名，再拖入两份文件。",
    "duplicate": "地块编号有重复，请先核对编号。",
    "empty": "文件里没有要素，请检查导出范围。",
    "unknown": "这句话还没听懂。可以说“离水源 500 米以内的地块有哪些”或“改成 800 米”。",
    "undo": "没有可撤销的结果。",
    "missing": "请先添加两份数据，或者说“用示例数据试试”。",
    "failed": "这次没算出来，已保留原结果。请检查数据和距离。",
    "save_mismatch": "刚才的请求未保存。项目记录核对失败，请检查备份。",
    "write_failed": "写入项目失败，刚才的请求未保存。请检查磁盘空间和项目的写入权限后重试。",
    "chat_changed": "其他窗口已更新这段对话。刚才的请求未保存，请核对当前结果后重新发送。",
    "stopped": "已停止，原结果没有改变。",
    "need": "要查离水源多远的地块？",
    "radius_range": "当前缓冲区分析支持 0.01 至 50,000 米。请核对半径和单位。",
    "number": "这句话里的距离不明确。请只写一个距离，例如 800 米。",
    "scope": "有些条件没能识别。请保留要用的数据和筛选条件，先说明一项要做的操作。",
}
SAMPLE = "用示例数据试试"
COVERAGE_EXPORT = "已核对 {count} 个地块的覆盖面，可导出为 GeoPackage。"
COVERAGE_EMPTY = "没有正面积交集，覆盖图层为空。"
UNCOVERED = "未覆盖图层含 {count} 个地块，已回读核对投影、边界、编号和面积，可导出为 GeoPackage。"
UNCOVERED_EMPTY = "所选地块均已覆盖，未覆盖面已导出为空图层。已回读核对图层和投影。"
UNCOVERED_NONE = "此次筛选没有选中地块，未覆盖面已导出为空图层。已回读核对图层和投影。"
GPKG_STEPS = ["读取图层目录", "核对登记坐标系和候选编号字段"]
GPKG_NAME = "图层、字段或类型名称为空、过长或包含控制字符。"
GPKG_COLUMNS = "无法读取字段或单层列数超过 {MAX_FIELDS}。"
GPKG_NO_CRS = "坐标参考记录缺失或重复。"
GPKG_NO_EPSG = "缺少可核验的 EPSG 标识。"
GPKG_MISMATCH = "坐标系定义与 EPSG 标识不一致。"
GPKG_UNVERIFIED = "缺少可核验的坐标系定义。"
GPKG_UNKNOWN_CRS = "无法解析 EPSG 或坐标系定义。"
GPKG_TABLE = "缺少对应的普通要素表。"
GPKG_REGISTRATION = "几何列登记缺失或重复。"
GPKG_POLYGON = "地块仅接受 Polygon 或 MultiPolygon。"
GPKG_XY = "地块要求纯二维 XY，不能含 Z 或 M 维声明。"
GPKG_GEOMETRY_COLUMN = "几何列名称或实际声明类型与登记不符。"
GPKG_PRIMARY = "缺少唯一的整数主键。"
GPKG_UNSPECIFIED = "未声明"
GPKG_SRS_ID = "目录和几何列的坐标参考编号不一致。"
GPKG_SOURCE = "与当前方案源 EPSG:{source} 不一致。"
GPKG_EXTENT = "登记范围不完整或坐标顺序异常。"
GPKG_DIRECTORY = "缺少 GeoPackage 矢量目录表。"
GPKG_EMPTY = "没有已登记的矢量图层，请选择包含地块面的 GeoPackage。"
GPKG_LAYER_LIMIT = "单次最多核对 {MAX_LAYERS} 个矢量图层。"
GPKG_DUPLICATE = "矢量图层重复登记，请重新导出。"
GPKG_FILE = "请提供独立、完整的 .gpkg 文件。"
GPKG_PAGE = "文件页不完整或页大小无效，请重新导出。"
GPKG_SIZE = "文件长度与登记页数不符，请重新导出。"
GPKG_WAL = "请关闭写入并导出独立 GeoPackage，不支持依赖 WAL 的文件。"
GPKG_BUDGET = "目录损坏、不完整或超出读取预算，请重新导出标准 GeoPackage。"
GPKG_CHECKED = "已检查附件，GeoPackage 仅核对图层目录，未读取要素。"
GPKG_OPEN_MEMORY = (
    "打开此文件估计还需 {needed:,} 字节内存，本机当前可用 {free:,} 字节。请释放内存后重试。"
)
GPKG_OPEN_UNKNOWN = "无法获取所需内存，本次未打开地理数据库。请释放内存后重试。"
GPKG_UNSUPPORTED = "暂不支持这个图层的坐标系。"
GPKG_FIELDS = "可用编号字段 {fields}"
GPKG_REGISTERED = "图层“{name}”登记为 EPSG:{code}。"
GPKG_REGISTERED_BOUNDS = "登记范围为 ({}, {}) 至 ({}, {})。"
GPKG_SUMMARY = (
    "GeoPackage 有 {count} 个矢量图层，{candidates} 个符合地块面目录要求。仅核对目录，未读取要素。"
)
GPKG_HEADER = "按主键顺序，地块第 {row} 行缺少有效的 GeoPackage 几何头。"
GPKG_FLAGS = "按主键顺序，地块第 {row} 行含空、扩展或非二维几何标记。"
GPKG_GEOMETRY_SRS = "按主键顺序，地块第 {row} 行坐标参考编号与图层登记不符。"
GPKG_STALE_HEADER = "有 {count} 个地块的几何包络与实际边界不符，首处按主键顺序为第 {row} 行"
GPKG_STALE_LAYER = "地块边界超出登记范围"
GPKG_MEASURED = "{reason}，已按实际边界计算。"
GPKG_UNREADABLE = "按主键顺序，地块第 {row} 行无法解析面几何。请核对各环的首尾坐标及文件是否完整。"
GPKG_EMPTY_FACE = "按主键顺序，地块第 {row} 行的面为空。"
GPKG_EMPTY_PART = "按主键顺序，地块第 {row} 行第 {part} 部分（第 {part} 个面）为空。"
GPKG_EMPTY_RING = "按主键顺序，地块第 {row} 行第 {part} 个面第 {ring} 个内环为空。"
GPKG_TOPOLOGY = "按主键顺序，第 {row} 行。{reason}"
GPKG_GEOMETRY_TYPE = "按主键顺序，地块第 {row} 行实际几何与登记的二维面类型不符。"
GPKG_LAYER_NOT_FOUND = "未找到选定的地块图层，请重新核对。"
GPKG_INVALID_LAYER = "选定的图层不符合要求。"
GPKG_BAD_ID = "按主键顺序，图层“{layer}”的“{field}”第 {row} 行不是有效编号，请使用整数或不超过 80 个可打印字符的非空文本。"
GPKG_REPEATED_ID = (
    "按主键顺序，图层“{layer}”的“{field}”第 {row} 行与第 {previous} 行的编号去除首尾空白后相同。"
)
GPKG_ID_FIELD = "请选择图层中的文本或整数字段作为地块编号。"
GPKG_NO_PARCELS = "选择的图层没有地块。"
GPKG_MEMORY_UNKNOWN = "无法读取本机可用内存，本次未读取地块。"
GPKG_MEMORY = "读取这层地块估计还需 {needed:,} 字节内存，本机当前可用 {free:,} 字节。请释放内存后重试。"
GPKG_USED = "{name} 使用图层“{layer}”，地块编号取自“{field}”。"
GPKG_RETRY_LAYER = "图层“{layer}”未通过检查，原文件和计算条件已保留。要换用哪个图层？"
GPKG_ASK_LAYER = "{name} 有多个地块面图层。要用哪一层？"
GPKG_ASK_ID = "{name} 要用哪一列作为地块编号？"
GPKG_LAYER_OPTION = "使用图层“{value}”"
GPKG_ID_OPTION = "使用编号“{value}”"
GPKG_NOTE = (
    "导出图层保留地块编号和该部分的面积（平方米）。文件内部的修改时间统一为 1970-01-01，便于重复校验。"
)
GRID_TITLE = "缓冲区分析"
SOURCE_ROLE = "源 "
PLANE_ROLE = "计算投影 "
DIRECTION_QUESTION = "哪一个编号表示原数据的坐标系，哪一个用来计算距离？请核对后选择完整的说法，或直接写明两个编号的用途。"
ADVICE_STEPS = ["读取并核对原始坐标范围", "换算经纬度", "查找符合登记范围的投影带"]
ADVICE_NAME = "点表投影建议"
ADVICE_DESCRIPTION = "按点表原始坐标系、全体点位与本机 EPSG 登记范围核对投影带，不转换原文件。"
ADVICE_INPUT = "仅凭地名无法确定项目坐标系。请添加注明原始坐标系的点表，再说“推荐投影”。"
ADVICE_OPTION = "EPSG:{code}"
ADVICE_FOUND = "按点表的 EPSG:{source} 和全部 {count} 个点核对，候选为 EPSG:{epsg}（{label}）。请核对项目的坐标要求。"
ADVICE_PREFIX = "若要求东坐标含带号，可选 EPSG:{code}。"
ADVICE_UNCERTAIN = "按点表的 EPSG:{source} 和全部 {count} 个点，无法确定唯一的投影带。请核对覆盖范围和项目指定的目标投影。"
ADVICE_WEB = "点表为网页墨卡托投影，需先转回 WGS 84 经纬度再核对分带。"
GUIDE_CGCS = "CGCS2000 三度带，中央经线 {central}°E，东坐标不含带号"
GUIDE_UTM = "WGS 84，UTM {zone} 带"
GUIDE_GEOGRAPHIC = "目前仅为 CGCS2000 或 WGS 84 经纬度提供分带建议。"
GUIDE_UNAVAILABLE = "本机投影登记或转换无法完整核对，未给出候选，请人工复核。"
GUIDE_NO_COMMON = "未得到两层共用的候选，地块与外扩后的缓冲对象可能跨带或靠近带界。"
GUIDE_NO_ZONE = "范围跨带或靠近带界，未给出候选。"
GUIDE_MATCH = "候选与计算投影一致。"
GUIDE_MISMATCH = "候选与计算投影不同，请复核。"
GUIDE_OPTION = "按地块范围和缓冲半径核对，候选 EPSG:{epsg}（{label}）。"
GUIDE_ANSWER = "计算投影 EPSG:{epsg}"
GUIDE_USED = "实际计算 EPSG:{epsg}。{reason}"
GUIDE_INCOMPLETE = "输入尚未完整核对，未给出候选。"
RADIUS_UNAVAILABLE = "“{value}”超过缓冲区分析支持的最大半径，未列入选项。"
GRID_QUESTIONS = {
    "radius": "缓冲半径需要一个明确的距离和单位，例如 300 米。你要用多远？",
    "source": "输入数据用的是哪个坐标系？请按资料填写源 EPSG 编号。",
    "epsg": "用哪个投影计算距离和面积？请填写计算投影的 EPSG 编号。",
}
GRID_SHARED = "源坐标和计算投影按指令共用同一编号。"
SHARED_PROJECTION_CHOICE = (
    "测量点表的共同投影有多个候选。请核实源点和参考点的坐标系，给出一个共同使用的 EPSG 编号。"
)
PARCEL_PROJECTION_CHOICE = "地块源 EPSG 有多个候选。请按地块文件的原始坐标系给出一个投影编号。"
GRID_DECLARATION = "按指定的源 EPSG:{source} 和计算投影 EPSG:{epsg} 处理，缓冲对象为 {name}。"
RADIUS_PRECISION = "当前精度无法完整保留这个距离，舍入可能改变统计范围。请核对后重新说明距离和单位。"


def radius_text(value: float) -> str:
    # Keep the shortest stored decimal in plain notation, including all
    # significant digits near a parcel boundary.
    return format(Decimal(str(value)), "f").removesuffix(".0")


DISTANCE_AMBIGUOUS = "距离有歧义，请写明一个数值和长度单位。"
DISTANCE_AREA = "这里需要长度，不能用面积或体积。"
AREA_HEADING = "缓冲叠加面积核对（全部输入地块）"
AREA_FIELDS = {
    "parcel_area": "地块总面积",
    "union": "缓冲并集面积",
    "area": "共同覆盖面积",
    "uncovered": "地块未覆盖面积",
    "outside_parcels": "地块外缓冲面积",
}
AREA_LINE = "{label}　{number} m²"
AREA_APPROX = "　≈ {value} {unit}"
AREA_DISPLAY_NOTE = "表格按{unit}显示，CSV 与空间文件保留原始平方米数值。"
SAME_DISPLAY_UNIT = "面积单位仍为{unit}，"
GRID_AREA = "{radius} 米缓冲区覆盖{side} {count} 个地块。去除重叠后，覆盖面积约 {value} {unit}。"
GRID_MERCATOR = "墨卡托投影变形会影响图面距离和面积，不能作为实地测量结果。"
GRID_WEB = "已按明确指定的 Web 墨卡托计算图面距离和面积，投影变形会影响数值，不能作为实地测量结果。"
BUFFER_TITLE = "水源缓冲区分析"
BUFFER_ANSWER = "{radius} 米缓冲区覆盖{side} {count} 个地块，实际覆盖约 {mu} 亩，已将重叠部分去重。"
BUFFER_NOTE = "按每象限 64 段近似圆弧，只统计有面积的交集，相切不计入。"
TITLE = "水源周边地块"
NEAR_REFERENCE = "查询对象"
POLYGON_ROLES = "统计“{parcels}”中的地块，参照面为“{reference}”。"
NEAR_FILE = "“{name}”中的地物"
MEASURE_FILE = "参照的是第 {position} 份文件“{name}”中的第 {feature} 个地物。"
NEAR_ASK = "要查离{site}多远的地块？"
NEAR_TITLE = "周边地块"
REFERENCE_REVIEW = "本图按“{name}”预览距离，无法确认该图层是水源，请核对参照图层。"
ASSUMPTION = "未声明坐标系的 GeoJSON 按经纬度读取，东经在前。"
PROJECTION = "按 {code} 的投影平面计算距离和整块面积。"
SIDES = {"all": "", "east": "东侧", "west": "西侧"}
SIDE_NOTE = "按全部地块范围的东西中线划分，以地块中心所在一侧为准。"
ANSWER = "距{site} {radius} 米以内，{side}有 {count} 个地块，整块面积共 {mu} 亩。"
EXPLORATION = "探索预览，按地块到参照地物的最近距离筛选，含边界。"
BUFFER = "虚线范围是近似示意，筛选使用实际距离。"
DEMO = "演示数据"
STEPS = ["读取并核对原始坐标", "核对投影与边界", "计算距离和面积", "保存图表"]
RENAMED = "图名已改成“{title}”。"
RECHECK_THRESHOLD = "上次保存的阈值与原话不一致，已保留刚补充的条件。请核对后重新说明阈值。"
RENAMED_THRESHOLD = "这张图沿用旧版结果，所用阈值与原话不一致。请核对后重新指定阈值。"
RESTORED = "已回到第 {version} 版。"
ASK_OPTIONS = ["500 米", "800 米", "你定"]
DEFAULT_DISTANCE = "按示例距离 500 米计算。"
BUFFER_PRESET = "按你的要求采用缓冲区分析预设半径 300 米，仅供探索。"
PRESET_PREFIX = "按预设半径计算，"
PRESET_REPLY = "半径你定"
PRESET_OPTION = "半径你定（预设 300 米）"
WAVELENGTH_INVALID = "第 {layer} 层的中心波长无效，请核对 eo:bands 中以微米表示的数值。"
WAVELENGTH_CONFLICT = "第 {layer} 层的中心波长与波段标注或 Sentinel-2A 波段表不符。"
BAND_ROLES = {"red_band": "红光", "nir_band": "近红外"}
BAND_VERSIONS = "内嵌 eo:bands 有多个不同版本。"
BAND_ENTRY_INVALID = "内嵌 eo:bands 损坏或层数不符。"
BAND_NAME_INVALID = "内嵌 eo:bands 的名称格式有误。"
BAND_CONFLICT = "第 {layer} 层有相互冲突的标签。"
BAND_NAMED_CONFLICT = "第 {layer} 层的名称和光谱用途与需求冲突。"
BAND_SENSOR_CONFLICT = "第 {layer} 层的名称和光谱用途与 Sentinel-2A 波段表不符。"
BAND_UNCLEAR = "第 {layer} 层有无法完整核对的波段标签，未自动选层。"
BAND_OTHER = "第 {layer} 层还标有其他波段用途。"
BAND_DUPLICATE = "多个波段标注为{role}，无法唯一定位。"
BAND_MISSING = "缺少可识别的{name}标签。"
BAND_DISAGREEMENT = (
    "用途与文件标签不一致。标签显示红光第 {red_band} 层、近红外第 {nir_band} 层，请先复核产品说明。"
)
