import java.lang.reflect.Method;

/** Writes the MIUI14 rear-screen AOD style preference (MMKV "category").
 *  usage: ThemeApply current <libmmkv.so>
 *         ThemeApply <bg> <libmmkv.so>
 *  bg = cactus | ghost | spaceman | spirit | succulent | tree | imagebutterfly
 */
public class ThemeApply {
    public static void main(String[] args) throws Exception {
        if (args.length < 2) { System.out.println("usage: ThemeApply <current|bg> <libmmkv.so>"); return; }
        String bg = args[0];
        System.load(args[1]);
        Class<?> mk = Class.forName("com.tencent.mmkv.MMKV");
        Method init = mk.getMethod("initialize", String.class);
        init.invoke(null, "/data/user/0/com.xiaomi.misubscreenui/files/mmkv");
        Object kv = mk.getMethod("mmkvWithID", String.class, int.class).invoke(null, "category", 2);
        Method getS = mk.getMethod("getString", String.class, String.class);
        String cur = (String) getS.invoke(kv, "oneline", "");
        if ("current".equals(bg)) {
            System.out.println(cur == null ? "" : cur);
            return;
        }
        if (cur == null || cur.isEmpty()) {
            cur = "{\"aod_current_fragment\":2,\"attribute_flag\":0,\"bg\":\"\",\"color\":\"aod_pure_color_1\",\"is_change_color_alongtime\":false,\"name\":\"oneline\"}";
        }
        String json = cur.replaceAll("\"bg\":\"[^\"]*\"", "\"bg\":\"" + bg + "\"");
        mk.getMethod("putString", String.class, String.class).invoke(kv, "aod_category_name", "oneline");
        mk.getMethod("putString", String.class, String.class).invoke(kv, "oneline", json);
        try { mk.getMethod("sync").invoke(kv); } catch (Throwable t) { }
        try { mk.getMethod("close").invoke(kv); } catch (Throwable t) { }
        System.out.println("OK " + json);
    }
}
