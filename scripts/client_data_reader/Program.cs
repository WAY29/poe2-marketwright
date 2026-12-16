using System.Runtime.InteropServices;
using LibBundle3;
using LibBundle3.Records;
using LibBundledGGPK3;
using BundleIndex = LibBundle3.Index;

var (archivePath, outputDir, oodlePath) = (args[0], args[1], args[2]);
try
{
    var oodle = NativeLibrary.Load(oodlePath);
    NativeLibrary.SetDllImportResolver(typeof(Oodle).Assembly,
        (name, _, _) => name == "oo2core" ? oodle : IntPtr.Zero);

    using var archive = ReadOnlyBundles.Open(archivePath);
    if (Path.GetExtension(archivePath).Equals(".ggpk", StringComparison.OrdinalIgnoreCase))
    {
        using var ggpk = new BundledGGPK(archive, leaveOpen: true, parsePathsInIndex: false);
        ExportTables(ggpk.Index, outputDir);
    }
    else
    {
        using var index = new BundleIndex(archive, leaveOpen: true, parsePaths: false,
            bundleFactory: new ReadOnlyBundles(Path.GetDirectoryName(archivePath)!));
        ExportTables(index, outputDir);
    }
    return 0;
}
catch (Exception error)
{
    Console.Error.WriteLine($"{archivePath}: {error.GetType().Name}: {error.Message}");
    return 1;
}

static void ExportTables(BundleIndex index, string outputDir)
{
    foreach (var (locale, folder) in new[] { ("en", ""), ("zh_TW", "Traditional Chinese/") })
    {
        foreach (var table in new[] { "Words", "BaseItemTypes", "Mods", "ItemClasses", "ClientStrings", "ActiveSkills", "FlavourText", "Tags" })
        {
            if (table == "Tags" && locale != "en") continue;
            var path = $"Data/Balance/{folder}{table}.datc64";
            if (!index.TryGetFile(path, out var file))
                throw new FileNotFoundException($"Client table is missing: {path}");
            using var output = File.Create(Path.Combine(outputDir, $"{locale}-{table}.datc64"));
            output.Write(file.Read().Span);
        }
    }
    const string descriptions = "Data/StatDescriptions/stat_descriptions.csd";
    if (!index.TryGetFile(descriptions, out var stats))
        throw new FileNotFoundException($"Client stat descriptions are missing: {descriptions}");
    File.WriteAllBytes(Path.Combine(outputDir, "stats.csd"), stats.Read().ToArray());
}

sealed class ReadOnlyBundles(string directory) : IBundleFactory
{
    public static FileStream Open(string path) =>
        File.Open(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);

    public Bundle GetBundle(BundleRecord record) => new(Open(Path.Combine(directory, record.Path)), record: record);
    public Stream CreateBundle(string path) => throw new NotSupportedException();
    public bool DeleteBundle(string path) => throw new NotSupportedException();
}
